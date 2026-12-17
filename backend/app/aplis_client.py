"""Cliente único da API de integração do apLIS (RF-29).

Por segurança, este cliente só executa comandos de LEITURA. Gravações no apLIS
acontecem apenas pelo worker, pelas telas, e sempre com confirmação no painel.
"""
from __future__ import annotations

import re
from typing import Any

import httpx

COMANDOS_PERMITIDOS = frozenset({"requisicaoStatus", "requisicaoResultado", "requisicaoListar", "requisicaoLaudo"})


class AplisErro(Exception):
    def __init__(self, mensagem: str, codigo: Any = None, transitorio: bool = False):
        super().__init__(mensagem)
        self.codigo = codigo
        self.transitorio = transitorio


def cod_numerico(requisicao: str) -> int:
    """'126-10001' -> 12610001 (a API pede codRequisicao numérico). Calibrar no ambiente real."""
    digitos = re.sub(r"\D", "", requisicao)
    if not digitos:
        raise ValueError(f"requisição inválida: {requisicao!r}")
    return int(digitos)


class AplisClient:
    def __init__(self, base_url: str, usuario: str, senha: str, timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None):
        self._url = f"{base_url.rstrip('/')}/api/integracao.php"
        self._logout = f"{base_url.rstrip('/')}/api/logout.php"
        self._http = httpx.Client(auth=(usuario, senha), timeout=timeout, transport=transport)

    def close(self) -> None:
        try:
            self._http.get(self._logout)
        except httpx.HTTPError:
            pass
        self._http.close()

    def __enter__(self) -> "AplisClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def chamar(self, cmd: str, dat: dict) -> dict:
        if cmd not in COMANDOS_PERMITIDOS:
            raise PermissionError(f"Comando {cmd!r} não é permitido por este cliente (somente leitura).")
        try:
            r = self._http.post(self._url, json={"ver": 1, "cmd": cmd, "dat": dat})
        except (httpx.TimeoutException, httpx.NetworkError) as e:
            raise AplisErro(f"Sem resposta do apLIS: {e}", transitorio=True) from e
        if r.status_code == 401:
            raise AplisErro("Usuário ou senha da API do apLIS recusados.", codigo=401)
        if r.status_code >= 500:
            raise AplisErro(f"apLIS respondeu {r.status_code}.", codigo=r.status_code, transitorio=True)
        try:
            corpo = r.json()
        except ValueError as e:
            raise AplisErro(f"Resposta inválida do apLIS (HTTP {r.status_code}).", codigo=r.status_code) from e
        dados = corpo.get("dat") or {}
        if not dados.get("sucesso"):
            raise AplisErro(dados.get("msgErro") or "Erro desconhecido do apLIS.", codigo=dados.get("codErro"))
        return dados

    def status(self, requisicao: str) -> dict:
        return self.chamar("requisicaoStatus", {"codRequisicao": cod_numerico(requisicao)})

    def resultado(self, requisicao: str) -> dict:
        return self.chamar("requisicaoResultado", {"codRequisicao": cod_numerico(requisicao)})

    def listar(self, **filtros: Any) -> dict:
        return self.chamar("requisicaoListar", filtros)
