"""Login do apLIS de quem usa o painel (decisão do João, 18/12).

A pessoa entra no painel com o usuário e a senha do apLIS. A senha:
- é conferida no apLIS e NUNCA é gravada em claro, nem em log;
- fica só na memória da API, cifrada, enquanto a sessão do painel vale;
- ao iniciar uma lista, vai cifrada para a execução, para o robô entrar no apLIS;
- é apagada da execução quando a lista termina ou é cancelada.
A chave vem do SESSION_SECRET do .env (a API e o robô usam o mesmo).
"""
from __future__ import annotations

import base64
import hashlib
import json
import threading
import time

from cryptography.fernet import Fernet, InvalidToken

from .aplis_client import AplisClient, AplisErro
from .config import get_settings

_memoria: dict[int, tuple[str, float]] = {}  # usuario_id -> (credencial cifrada, expira em)
_lock = threading.Lock()


def _fernet() -> Fernet:
    segredo = get_settings().session_secret
    if len(segredo) < 32:
        raise RuntimeError("SESSION_SECRET ausente ou curto (mínimo 32 caracteres) no .env")
    chave = hashlib.sha256(b"robo-ihq/aplis/" + segredo.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(chave))


def cifrar(usuario: str, senha: str) -> str:
    return _fernet().encrypt(json.dumps({"u": usuario, "s": senha}).encode()).decode()


def decifrar(token: str) -> tuple[str, str] | None:
    try:
        d = json.loads(_fernet().decrypt(token.encode()))
        return d["u"], d["s"]
    except (InvalidToken, ValueError, KeyError, TypeError):
        return None


def guardar_na_sessao(usuario_id: int, usuario: str, senha: str, duracao_s: int) -> None:
    with _lock:
        _memoria[usuario_id] = (cifrar(usuario, senha), time.time() + duracao_s)


def da_sessao(usuario_id: int) -> str | None:
    """Credencial cifrada da sessão atual, ou None se a pessoa não entrou com o login do apLIS."""
    with _lock:
        item = _memoria.get(usuario_id)
        if not item:
            return None
        if item[1] < time.time():
            _memoria.pop(usuario_id, None)
            return None
        return item[0]


def esquecer(usuario_id: int) -> None:
    with _lock:
        _memoria.pop(usuario_id, None)


class LoginAplisRecusado(Exception):
    pass


class AplisIndisponivel(Exception):
    pass


def conferir_no_aplis(usuario: str, senha: str) -> None:
    """Confere usuário e senha na API do apLIS com um comando só de leitura.

    401 = senha recusada. Só uma resposta JSON do apLIS com codErro (ex.: "requisição não encontrada")
    prova que o login foi aceito; qualquer outra coisa (HTML, 404, rede) não deixa entrar.
    """
    s = get_settings()
    try:
        with AplisClient(s.aplis_url, usuario, senha, timeout=15) as c:
            c.status("100-0000")
    except AplisErro as e:
        if e.codigo == 401:
            raise LoginAplisRecusado() from e
        if not e.negocio:
            raise AplisIndisponivel(str(e)) from e
        # erro de negócio (ex.: requisição inexistente): o login foi aceito
