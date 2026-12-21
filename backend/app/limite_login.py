"""Limite de tentativas de login (contra chute de senha).

Cada senha errada conta para o usuário digitado e para o endereço de onde veio o pedido. Passando do limite
dentro da janela, novas tentativas são recusadas (HTTP 429) até a janela andar, sem consultar o apLIS
(assim o painel não ajuda a bloquear a conta de ninguém lá). Um login certo zera a contagem do usuário.
Fica na memória da API: reiniciar a API zera tudo.
"""
from __future__ import annotations

import threading
import time
from collections import deque

JANELA_S = 15 * 60
MAX_POR_USUARIO = 5
MAX_POR_ENDERECO = 20

_falhas: dict[str, deque[float]] = {}
_lock = threading.Lock()


def _chaves(usuario: str, endereco: str | None) -> list[tuple[str, int]]:
    chaves = [(f"u:{usuario.strip().lower()}", MAX_POR_USUARIO)]
    if endereco:
        chaves.append((f"ip:{endereco}", MAX_POR_ENDERECO))
    return chaves


def _recentes(chave: str, agora: float) -> deque[float]:
    fila = _falhas.get(chave, deque())
    while fila and fila[0] <= agora - JANELA_S:
        fila.popleft()
    return fila


def espera_s(usuario: str, endereco: str | None) -> int:
    """Segundos que faltam para poder tentar de novo (0 = pode tentar)."""
    agora = time.time()
    falta = 0.0
    with _lock:
        for chave, limite in _chaves(usuario, endereco):
            fila = _recentes(chave, agora)
            if len(fila) >= limite:
                falta = max(falta, fila[len(fila) - limite] + JANELA_S - agora)
    return int(falta) + 1 if falta > 0 else 0


def registrar_falha(usuario: str, endereco: str | None) -> None:
    agora = time.time()
    with _lock:
        for chave, _ in _chaves(usuario, endereco):
            fila = _recentes(chave, agora)
            fila.append(agora)
            _falhas[chave] = fila


def registrar_sucesso(usuario: str) -> None:
    with _lock:
        _falhas.pop(f"u:{usuario.strip().lower()}", None)


def limpar() -> None:
    """Usado nos testes."""
    with _lock:
        _falhas.clear()
