"""Extração de dados do laudo do caso de origem (RF-07, RNF-02)."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DadosLaudo:
    patologista: str | None
    topografias: list[str] = field(default_factory=list)
    # laudoMicro de cada topografia (mesma ordem de `topografias`); texto puro, sem HTML
    laudos_micro: dict[str, str] = field(default_factory=dict, repr=False)

    def laudo_micro(self, topografia: str | None) -> str:
        """Laudo microscópico da topografia usada na IHQ (ou da primeira, se não achar pelo nome)."""
        if topografia:
            for nome, texto in self.laudos_micro.items():
                if nome.casefold() == topografia.casefold():
                    return texto
        return next(iter(self.laudos_micro.values()), "")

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


def texto_puro(valor: str | None) -> str:
    """O laudoMicro pode vir em HTML (editor do apLIS): vira texto com quebras de linha."""
    import html
    import re
    t = valor or ""
    t = re.sub(r"(?i)<br\s*/?>", "\n", t)
    t = re.sub(r"(?i)</(p|div|li|tr|h\d)>", "\n", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = html.unescape(t).replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ")
    linhas = [ln.rstrip() for ln in t.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


def extrair(dat: dict) -> DadosLaudo:
    """`dat` é o retorno de requisicaoResultado (formato da doc da API v2)."""
    tops: list[str] = []
    micros: dict[str, str] = {}
    for proc in dat.get("procedimentos") or []:
        for t in proc.get("topografias") or []:
            nome = (t.get("nome") or "").strip()
            if nome and nome.casefold() not in {x.casefold() for x in tops}:
                tops.append(nome)
            textos = [texto_puro(d.get("laudoMicro")) for d in (t.get("diagnosticos") or []) if isinstance(d, dict)]
            textos = [x for x in textos if x]
            if nome and textos and nome not in micros:
                micros[nome] = "\n\n".join(textos)
    return DadosLaudo(patologista=_nome(dat.get("patologista1")), topografias=tops, laudos_micro=micros)
