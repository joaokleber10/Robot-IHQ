"""Etapas do fluxo de um caso, compartilhadas pela API e pelo worker."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Etapa:
    nome: str
    tela: str
    grava: bool   # True = altera dados no apLIS; exige confirmação no painel


ETAPAS: tuple[Etapa, ...] = (
    Etapa("Validar caso de origem", "API", False),
    Etapa("Ler patologista e topografia do laudo", "API", False),
    Etapa("Criar requisição de IHQ", "Admissão", True),
    Etapa("Mudar status para Imunopatologia", "Técnica", True),
    Etapa("Preencher dados técnicos e parecer", "Técnica", False),
    Etapa("Incluir lâminas do painel", "Técnica", False),
    Etapa("Salvar a Técnica", "Técnica", True),
    Etapa("Mudar status para Microscopia", "Técnica", True),
    Etapa("Preencher diagnóstico e laudo microscópico", "Microscopia", True),
    Etapa("Marcar interpretação dos anticorpos", "Microscopia", True),
    Etapa("Conferir status final", "API", False),
)

VALIDAR, LER_LAUDO, ADMISSAO, STATUS_IMUNO, PREENCHER, LAMINAS, SALVAR, STATUS_MICRO, DIAGNOSTICO, INTERPRETAR, CONFERIR = range(len(ETAPAS))


def proxima_etapa(etapa_atual: int, formulario_aberto: bool = True) -> int:
    """Próxima etapa a executar, dada a última concluída.

    Preencher e Incluir lâminas só ficam gravados no apLIS em Salvar. Se o robô
    reiniciou (formulário perdido) entre elas, refaz a partir de Preencher (RF-11).
    """
    if etapa_atual in (PREENCHER, LAMINAS) and not formulario_aberto:
        return PREENCHER
    return etapa_atual + 1
