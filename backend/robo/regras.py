"""Regras puras (sem navegador), testáveis: checagem de IHQ já aberta pelos Exames Anteriores."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

NUMERO = re.compile(r"\b(\d{3}-\d{4,6})\b")
DATA = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")


@dataclass
class LinhaExame:
    numero: str
    data: date | None
    texto: str  # texto da linha, para ver o nome do exame


def ler_linha(texto: str) -> LinhaExame | None:
    m = NUMERO.search(texto)
    if not m:
        return None
    d = DATA.search(texto)
    quando = date(int(d.group(3)), int(d.group(2)), int(d.group(1))) if d else None
    return LinhaExame(m.group(1), quando, " ".join(texto.split()))


@dataclass
class Veredito:
    ihq: str | None = None          # IHQ já aberta para este caso
    duvida: str | None = None       # não dá para decidir sozinho: o caso para para conferência


def ihq_do_caso(original: str, linhas: list[LinhaExame], digito_ihq: str = "7", digito_origem: str = "1",
                nome_exame: str = "IMUNOISTOQU") -> Veredito:
    """Decide se o caso de origem já tem IHQ, olhando todos os exames do paciente.

    - IHQ = número que começa com 7 (de qualquer ano) e cujo exame é de imuno-histoquímica.
    - Só conta IHQ admitida no mesmo dia ou depois do caso de origem.
    - Se o paciente tem outro caso de origem entre o nosso e a IHQ, não dá para saber de qual
      caso ela é: devolve dúvida.
    """
    def eh_ihq(l: LinhaExame) -> bool:
        return l.numero.startswith(digito_ihq) and nome_exame.casefold() in _sem_acento(l.texto).casefold()

    nosso = next((l for l in linhas if l.numero == original), None)
    ihqs = [l for l in linhas if eh_ihq(l)]
    if not ihqs:
        return Veredito()
    if nosso is None or nosso.data is None:
        return Veredito(duvida=f"O paciente tem IHQ ({', '.join(l.numero for l in ihqs)}), mas não achei a data do "
                               f"{original} nos Exames Anteriores. Confira no apLIS.")
    candidatas = [l for l in ihqs if l.data is None or l.data >= nosso.data]
    if not candidatas:
        return Veredito()  # só IHQs mais antigas que o caso: são de outro caso
    outras_origens = [l for l in linhas if l.numero != original and l.numero.startswith(digito_origem)
                      and l.data is not None and l.data >= nosso.data]
    for ihq in candidatas:
        if ihq.data is None:
            return Veredito(duvida=f"A IHQ {ihq.numero} está sem data nos Exames Anteriores. Confira no apLIS.")
        if any(o.data <= ihq.data for o in outras_origens):
            return Veredito(duvida=f"O paciente tem outro caso de origem perto da IHQ {ihq.numero}; não dá para saber "
                                   f"se ela é do {original}. Confira no apLIS.")
    return Veredito(ihq=candidatas[0].numero)


def _sem_acento(s: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
