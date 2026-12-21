"""Login do painel (RNF-07): senha com PBKDF2 e sessão em cookie HttpOnly assinado."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session, select

from .config import get_settings
from .db import get_session
from .models import Papel, Usuario

COOKIE = "robo_ihq_sessao"
DURACAO_S = 8 * 3600
_ITER = 240_000


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode(), sal, _ITER)
    return f"pbkdf2_sha256${_ITER}${sal.hex()}${dk.hex()}"


def conferir_senha(senha: str, armazenado: str) -> bool:
    try:
        _, it, sal, dk = armazenado.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", senha.encode(), bytes.fromhex(sal), int(it))
        return hmac.compare_digest(calc.hex(), dk)
    except (ValueError, TypeError):
        return False


def _segredo() -> bytes:
    s = get_settings().session_secret
    if len(s) < 32:
        raise RuntimeError("SESSION_SECRET ausente ou curto (mínimo 32 caracteres) no .env")
    return s.encode()


def criar_token(usuario: Usuario) -> str:
    """Cookie assinado com o id do usuário, a versão da sessão dele e a validade."""
    dados = {"u": usuario.id, "v": usuario.sessao_versao, "exp": int(time.time()) + DURACAO_S}
    corpo = base64.urlsafe_b64encode(json.dumps(dados).encode()).decode()
    assinatura = hmac.new(_segredo(), corpo.encode(), hashlib.sha256).hexdigest()
    return f"{corpo}.{assinatura}"


def ler_token(token: str) -> tuple[int, int] | None:
    """(id do usuário, versão da sessão) de um cookie válido e no prazo; None se não for."""
    try:
        corpo, assinatura = token.rsplit(".", 1)
    except ValueError:
        return None
    esperado = hmac.new(_segredo(), corpo.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(esperado, assinatura):
        return None
    try:
        dados = json.loads(base64.urlsafe_b64decode(corpo.encode()))
        if dados.get("exp", 0) < time.time():
            return None
        return int(dados["u"]), int(dados.get("v", 0))
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def usuario_atual(request: Request, session: Session = Depends(get_session)) -> Usuario:
    token = request.cookies.get(COOKIE)
    lido = ler_token(token) if token else None
    usuario = session.get(Usuario, lido[0]) if lido else None
    # Depois de "Sair", a versão da sessão muda e os cookies antigos (mesmo copiados) deixam de valer.
    if not usuario or not usuario.ativo or usuario.sessao_versao != lido[1]:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")
    return usuario


def exigir_admin(usuario: Usuario = Depends(usuario_atual)) -> Usuario:
    if usuario.papel != Papel.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Apenas administradores podem fazer isso.")
    return usuario


def garantir_admin_inicial(session: Session) -> None:
    """Na primeira subida, cria o administrador a partir de ADMIN_USUARIO/ADMIN_SENHA_INICIAL."""
    s = get_settings()
    if session.exec(select(Usuario)).first() is not None or not s.admin_senha_inicial:
        return
    session.add(Usuario(nome=s.admin_usuario, senha_hash=hash_senha(s.admin_senha_inicial), papel=Papel.admin))
    session.commit()
