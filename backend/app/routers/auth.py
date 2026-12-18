import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlmodel import Session, select

from ..auth import COOKIE, DURACAO_S, conferir_senha, criar_token, exigir_admin, hash_senha, ler_token, usuario_atual
from .. import credenciais
from ..config import get_settings
from ..db import get_session
from ..models import Papel, Usuario
from ..schemas import Login, UsuarioNovo, UsuarioOut

router = APIRouter(tags=["acesso"])
log = logging.getLogger("robo_ihq.acesso")


def _out(u: Usuario) -> UsuarioOut:
    return UsuarioOut(id=u.id, nome=u.nome, papel=u.papel, ativo=u.ativo, origem=u.origem,
                      aplis_conectado=credenciais.da_sessao(u.id) is not None)


@router.post("/auth/login", response_model=UsuarioOut)
def login(dados: Login, response: Response, session: Session = Depends(get_session)):
    """Entra com a senha do painel (usuários locais, ex.: admin) ou com o login do apLIS (decisão do João, 18/12)."""
    u = session.exec(select(Usuario).where(Usuario.nome == dados.usuario)).first()
    if u and u.origem == "local":
        if not u.ativo or not conferir_senha(dados.senha, u.senha_hash):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos.")
    else:
        if u and not u.ativo:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Este usuário está desativado no painel.")
        try:
            credenciais.conferir_no_aplis(dados.usuario, dados.senha)
        except credenciais.LoginAplisRecusado:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos.") from None
        except credenciais.AplisIndisponivel:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                "O apLIS não respondeu para conferir o login. Tente de novo em instantes.") from None
        admins = get_settings().aplis_admins
        admin = "*" in admins or dados.usuario.lower() in admins  # "*": todo login do apLIS é admin
        if not u:  # primeiro acesso de quem usa o apLIS: vira operador do painel (ou admin, se em APLIS_ADMINS)
            u = Usuario(nome=dados.usuario, senha_hash="!", papel=Papel.admin if admin else Papel.operador,
                        origem="aplis")
            session.add(u)
            session.commit()
            session.refresh(u)
            log.info("Novo usuário do painel pelo login do apLIS: %s (%s)", u.nome, u.papel.value)
        elif admin and u.papel != Papel.admin:
            u.papel = Papel.admin
            session.add(u)
            session.commit()
            session.refresh(u)
            log.info("Usuário %s promovido a administrador (APLIS_ADMINS)", u.nome)
        credenciais.guardar_na_sessao(u.id, dados.usuario, dados.senha, DURACAO_S)
    response.set_cookie(COOKIE, criar_token(u.id), max_age=DURACAO_S, httponly=True, samesite="lax",
                        secure=get_settings().cookie_seguro, path="/")
    return _out(u)


@router.post("/auth/logout", status_code=204)
def logout(response: Response, request: Request):
    uid = ler_token(request.cookies.get(COOKIE, "")) if request.cookies.get(COOKIE) else None
    if uid:
        credenciais.esquecer(uid)
    response.delete_cookie(COOKIE, path="/")


@router.get("/auth/eu", response_model=UsuarioOut)
def eu(u: Usuario = Depends(usuario_atual)):
    return _out(u)


@router.get("/usuarios", response_model=list[UsuarioOut])
def listar_usuarios(_: Usuario = Depends(exigir_admin), session: Session = Depends(get_session)):
    return [_out(u) for u in session.exec(select(Usuario).order_by(Usuario.nome))]


@router.post("/usuarios", response_model=UsuarioOut, status_code=201)
def criar_usuario(dados: UsuarioNovo, _: Usuario = Depends(exigir_admin), session: Session = Depends(get_session)):
    if session.exec(select(Usuario).where(Usuario.nome == dados.nome)).first():
        raise HTTPException(status.HTTP_409_CONFLICT, "Já existe um usuário com esse nome.")
    u = Usuario(nome=dados.nome, senha_hash=hash_senha(dados.senha), papel=dados.papel)
    session.add(u)
    session.commit()
    session.refresh(u)
    return _out(u)
