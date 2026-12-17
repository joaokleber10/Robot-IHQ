from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from ..auth import COOKIE, DURACAO_S, conferir_senha, criar_token, exigir_admin, hash_senha, usuario_atual
from ..config import get_settings
from ..db import get_session
from ..models import Usuario
from ..schemas import Login, UsuarioNovo, UsuarioOut

router = APIRouter(tags=["acesso"])


def _out(u: Usuario) -> UsuarioOut:
    return UsuarioOut(id=u.id, nome=u.nome, papel=u.papel, ativo=u.ativo)


@router.post("/auth/login", response_model=UsuarioOut)
def login(dados: Login, response: Response, session: Session = Depends(get_session)):
    u = session.exec(select(Usuario).where(Usuario.nome == dados.usuario)).first()
    if not u or not u.ativo or not conferir_senha(dados.senha, u.senha_hash):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuário ou senha incorretos.")
    response.set_cookie(COOKIE, criar_token(u.id), max_age=DURACAO_S, httponly=True, samesite="lax",
                        secure=get_settings().cookie_seguro, path="/")
    return _out(u)


@router.post("/auth/logout", status_code=204)
def logout(response: Response):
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
