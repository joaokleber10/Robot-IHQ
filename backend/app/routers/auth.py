import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlmodel import Session, func, select

from ..auth import COOKIE, DURACAO_S, conferir_senha, criar_token, exigir_admin, hash_senha, ler_token, usuario_atual
from .. import credenciais, limite_login
from ..config import get_settings
from ..db import get_session
from ..models import Papel, Usuario
from ..schemas import Login, UsuarioNovo, UsuarioOut

router = APIRouter(tags=["acesso"])
log = logging.getLogger("robo_ihq.acesso")


def _out(u: Usuario) -> UsuarioOut:
    return UsuarioOut(id=u.id, nome=u.nome, papel=u.papel, ativo=u.ativo, origem=u.origem,
                      aplis_conectado=credenciais.da_sessao(u.id) is not None)


def _papel_aplis(usuario: str) -> Papel:
    """Quem entra pelo login do apLIS só é administrador se estiver em ADMINS_APLIS no .env."""
    return Papel.admin if usuario.lower() in get_settings().admins_aplis else Papel.operador


def _recusar(dados: Login, endereco: str | None) -> HTTPException:
    limite_login.registrar_falha(dados.usuario, endereco)
    return HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos.")


def _login_aplis_da_conta_local(u: Usuario, usuario: str, senha: str) -> None:
    """Conta do painel com o mesmo nome e senha de um login do apLIS (ex.: admin criado com os dados do apLIS).

    No modo real, sem conta do apLIS no .env, a lista não teria com que entrar no apLIS. Então tenta o mesmo
    usuário e senha no apLIS; se o apLIS aceitar, guarda como o login da sessão. Se não, segue só como conta local.
    """
    s = get_settings()
    if s.robo_modo != "real" or (s.aplis_usuario and s.aplis_senha):
        return
    try:
        credenciais.conferir_no_aplis(usuario, senha)
    except (credenciais.LoginAplisRecusado, credenciais.AplisIndisponivel):
        return
    credenciais.guardar_na_sessao(u.id, usuario, senha, DURACAO_S)
    log.info("Conta do painel %s também aceita no apLIS: listas reais usam esse login.", u.nome)


@router.post("/auth/login", response_model=UsuarioOut)
def login(dados: Login, request: Request, response: Response, session: Session = Depends(get_session)):
    """Entra com a senha do painel (usuários locais, ex.: admin) ou com o login do apLIS (decisão do João, 18/12)."""
    dados.usuario = dados.usuario.strip()
    endereco = request.client.host if request.client else None
    espera = limite_login.espera_s(dados.usuario, endereco)
    if espera:
        log.warning("Login bloqueado por excesso de tentativas: usuário %r, endereço %s", dados.usuario, endereco)
        minutos = max(1, round(espera / 60))
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Muitas tentativas com senha errada. Tente de novo em {minutos} min.",
                            headers={"Retry-After": str(espera)})
    # o apLIS não diferencia maiúsculas no usuário: "Rebert" e "rebert" são a mesma pessoa
    u = session.exec(select(Usuario).where(Usuario.nome == dados.usuario)).first() or \
        session.exec(select(Usuario).where(func.lower(Usuario.nome) == dados.usuario.lower())
                     .order_by(Usuario.id)).first()
    if u and u.origem == "local":
        if not u.ativo or not conferir_senha(dados.senha, u.senha_hash):
            raise _recusar(dados, endereco)
        _login_aplis_da_conta_local(u, dados.usuario, dados.senha)
    else:
        if u and not u.ativo:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Este usuário está desativado no painel.")
        try:
            credenciais.conferir_no_aplis(dados.usuario, dados.senha)
        except credenciais.LoginAplisRecusado:
            raise _recusar(dados, endereco) from None
        except credenciais.AplisIndisponivel:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE,
                                "O apLIS não respondeu para conferir o login. Tente de novo em instantes.") from None
        papel = _papel_aplis(dados.usuario)
        if not u:
            u = Usuario(nome=dados.usuario, senha_hash="!", papel=papel, origem="aplis")
            session.add(u)
            session.commit()
            session.refresh(u)
            log.info("Novo usuário do painel pelo login do apLIS: %s (%s)", u.nome, papel.value)
        elif u.papel != papel:
            log.info("Papel de %s no painel: %s -> %s (ADMINS_APLIS)", u.nome, u.papel.value, papel.value)
            u.papel = papel
            session.add(u)
            session.commit()
            session.refresh(u)
        credenciais.guardar_na_sessao(u.id, dados.usuario, dados.senha, DURACAO_S)
    limite_login.registrar_sucesso(dados.usuario)
    response.set_cookie(COOKIE, criar_token(u), max_age=DURACAO_S, httponly=True, samesite="strict",
                        secure=get_settings().cookie_seguro, path="/")
    return _out(u)


@router.post("/auth/logout", status_code=204)
def logout(response: Response, request: Request, session: Session = Depends(get_session)):
    """Sair encerra a sessão de verdade: o cookie (e qualquer cópia dele) deixa de valer em todos os navegadores."""
    lido = ler_token(request.cookies.get(COOKIE, "")) if request.cookies.get(COOKIE) else None
    u = session.get(Usuario, lido[0]) if lido else None
    if u and u.sessao_versao == lido[1]:
        u.sessao_versao += 1
        session.add(u)
        session.commit()
        credenciais.esquecer(u.id)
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
