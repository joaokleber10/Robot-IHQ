"""Extração de dados do laudo do caso de origem (RF-07, RNF-02)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DadosLaudo:
    patologista: str | None
    topografias: list[str] = field(default_factory=list)

    @property
    def topografia_unica(self) -> str | None:
        return self.topografias[0] if len(self.topografias) == 1 else None

    def motivo_pendencia(self) -> str | None:
        """Devolve o motivo para o caso ficar pendente de decisão, ou None se está tudo certo."""
        if not self.patologista:
            return "O laudo de origem não informa o patologista responsável."
        if not self.topografias:
            return "Nenhuma topografia encontrada no laudo de origem."
        if len(self.topografias) > 1:
            return f"O laudo de origem tem {len(self.topografias)} topografias: escolha qual vai na IHQ."
        return None


def _nome(p: object) -> str | None:
    if isinstance(p, dict):
        nome = (p.get("nome") or "").strip()
        return nome or None
    return None


def extrair(dat: dict) -> DadosLaudo:
    """`dat` é o retorno de requisicaoResultado (formato da doc da API v2)."""
    tops: list[str] = []
    for proc in dat.get("procedimentos") or []:
        for t in proc.get("topografias") or []:
            nome = (t.get("nome") or "").strip()
            if nome and nome.casefold() not in {x.casefold() for x in tops}:
                tops.append(nome)
    return DadosLaudo(patologista=_nome(dat.get("patologista1")), topografias=tops)
