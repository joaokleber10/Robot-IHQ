"""Interface do executor e o simulador (modo padrão, não abre o apLIS)."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path
from typing import Protocol

from app.laudo import DadosLaudo

from .erros import ErroRobo


class Executor(Protocol):
    real: bool

    def abrir(self) -> None: ...
    def fechar(self) -> None: ...
    def validar_origem(self, original: str) -> None: ...
    def buscar_ihq_existente(self, original: str) -> str | None: ...
    def ler_laudo(self, original: str) -> DadosLaudo: ...
    def criar_ihq(self, original: str) -> str: ...
    def mudar_status(self, ihq: str, para: str) -> None: ...
    def preencher_tecnica(self, ihq: str, original: str, supervisor: str, topografia: str) -> None: ...
    def incluir_laminas(self, ihq: str, anticorpos: list[str]) -> None: ...
    def salvar_tecnica(self, ihq: str) -> None: ...
    def preencher_diagnostico(self, ihq: str, diagnostico: str, modelo: str, laudo_origem: str) -> bool: ...
    def marcar_interpretacao(self, ihq: str, primeira: str, demais: str) -> int: ...
    def status_atual(self, ihq: str) -> str: ...
    def capturar(self, destino: Path) -> bool: ...


class Simulador:
    """Finge ser o apLIS. Nada sai do servidor.

    O resultado depende do último dígito do caso, para dar para ver todos os
    caminhos no painel:
      termina em 0 -> já tem IHQ aberta (já existente)
      termina em 7 -> laudo com duas topografias (usa a primeira)
      termina em 9 -> não encontrado no apLIS (erro)
      demais       -> segue até a Microscopia
    """

    real = False

    def __init__(self, espera_s: float = 0.8, prefixo_ihq: str = "726"):
        self.espera_s = espera_s
        self.prefixo = prefixo_ihq
        self._status: dict[str, str] = {}
        self._seq = 4000

    def _pausa(self) -> None:
        if self.espera_s:
            time.sleep(self.espera_s)

    def abrir(self) -> None:
        self._pausa()

    def fechar(self) -> None:
        pass

    def validar_origem(self, original: str) -> None:
        self._pausa()
        if original.endswith("9"):
            raise ErroRobo("nao_encontrado", f"{original} não existe no apLIS (simulação).")

    def buscar_ihq_existente(self, original: str) -> str | None:
        if original.endswith("0"):
            n = int(hashlib.sha1(original.encode()).hexdigest()[:6], 16) % 9000 + 1000
            return f"{self.prefixo}-{n}"
        return None

    def ler_laudo(self, original: str) -> DadosLaudo:
        self._pausa()
        if original.endswith("7"):
            return DadosLaudo("[PATOLOGISTA RESPONSÁVEL]", ["Pele da região dorsal", "Linfonodo axilar"],
                              {"Pele da região dorsal": "[LAUDO MICROSCÓPICO DE ORIGEM]"})
        return DadosLaudo("[PATOLOGISTA RESPONSÁVEL]", ["Pele"], {"Pele": "[LAUDO MICROSCÓPICO DE ORIGEM]"})

    def criar_ihq(self, original: str) -> str:
        self._pausa()
        self._seq += 1
        ihq = f"{self.prefixo}-{self._seq}"
        self._status[ihq] = "Microscopia - Seleção de Anticorpo"
        return ihq

    def mudar_status(self, ihq: str, para: str) -> None:
        self._pausa()
        self._status[ihq] = para

    def preencher_tecnica(self, ihq: str, original: str, supervisor: str, topografia: str) -> None:
        self._pausa()

    def incluir_laminas(self, ihq: str, anticorpos: list[str]) -> None:
        for _ in anticorpos:
            time.sleep(self.espera_s / 4)

    def salvar_tecnica(self, ihq: str) -> None:
        self._pausa()

    def preencher_diagnostico(self, ihq: str, diagnostico: str, modelo: str, laudo_origem: str) -> bool:
        self._pausa()
        return True

    def marcar_interpretacao(self, ihq: str, primeira: str, demais: str) -> int:
        self._pausa()
        return 6

    def status_atual(self, ihq: str) -> str:
        return self._status.get(ihq, "Microscopia")

    def capturar(self, destino: Path) -> bool:
        return False
