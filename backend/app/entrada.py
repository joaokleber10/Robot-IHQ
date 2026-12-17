"""Leitura da lista de casos: PDF ou planilha Excel (RF-01, RF-04).

O PDF real do laboratório ("Imunos a abrir") traz os números em colunas, como texto.
O prefixo muda a cada ano: 1AA = caso de origem (126 em 2026, 127 em 2027) e
7AA = IHQ (726, 727...). Só o primeiro dígito decide o tipo.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

VALIDO = re.compile(r"^\s*(\d{3})\s*-\s*(\d{4,6})\s*$")
# Procura números dentro de texto corrido (PDF): 126-17853, 126 - 3385...
NO_TEXTO = re.compile(r"(?<![\d-])(\d{3})\s*-\s*(\d{4,6})(?![\d-])")
# Parece um número de caso, mas está fora do padrão (ex.: 126-33, 12-3385, 126-1234567)
SUSPEITO_NO_TEXTO = re.compile(r"(?<![\d-])(\d{2,4})\s*-\s*(\d{1,9})(?![\d-])")

TAMANHO_MAXIMO = 10 * 1024 * 1024


class EntradaInvalida(ValueError):
    pass


@dataclass
class Item:
    numero: str
    local: str          # "página 1" ou "linha 12 (Plan1)"


@dataclass
class ResultadoEntrada:
    casos: list[Item] = field(default_factory=list)       # casos de origem, sem repetição, na ordem
    ihqs: list[Item] = field(default_factory=list)        # números de IHQ (começam com 7: 726, 727...)
    duplicados: list[Item] = field(default_factory=list)
    invalidos: list[Item] = field(default_factory=list)   # texto fora do padrão NNN-NNNN
    outros: list[Item] = field(default_factory=list)      # no padrão, mas nem origem (1..) nem IHQ (7..)

    def avisos(self) -> list[str]:
        av = []
        for d in self.duplicados:
            av.append(f"{d.numero} aparece mais de uma vez ({d.local}); entra na fila uma vez só.")
        for i in self.invalidos:
            av.append(f"'{i.numero}' ({i.local}) não está no formato 126-12345 e foi ignorado.")
        for o in self.outros:
            av.append(f"{o.numero} ({o.local}) não é caso de origem nem IHQ e foi ignorado.")
        if self.ihqs:
            av.append(f"{len(self.ihqs)} números de IHQ já existentes encontrados (ex.: {self.ihqs[0].numero}); "
                      "não entram como casos de origem.")
        return av


def normalizar(texto: str) -> str | None:
    m = VALIDO.match(str(texto))
    return f"{m.group(1)}-{m.group(2)}" if m else None


def prefixo_do_ano(digito: str, ano: int) -> str:
    """prefixo_do_ano("7", 2027) -> "727"."""
    return f"{digito}{ano % 100:02d}"


def _adicionar(res: ResultadoEntrada, vistos: set[str], numero: str, local: str, digito_ihq: str,
               digito_origem: str = "1") -> None:
    if numero in vistos:
        res.duplicados.append(Item(numero, local))
        return
    vistos.add(numero)
    if numero.startswith(digito_ihq):
        res.ihqs.append(Item(numero, local))
    elif numero.startswith(digito_origem):
        res.casos.append(Item(numero, local))
    else:
        res.outros.append(Item(numero, local))


def ler_pdf(conteudo: bytes, digito_ihq: str = "7") -> ResultadoEntrada:
    try:
        from pypdf import PdfReader
        leitor = PdfReader(io.BytesIO(conteudo))
        paginas = [(p.extract_text() or "") for p in leitor.pages]
    except Exception as e:  # PDF corrompido ou protegido
        raise EntradaInvalida(f"Não consegui abrir o PDF: {e}") from e
    res, vistos = ResultadoEntrada(), set()
    for n, texto in enumerate(paginas, start=1):
        validos_span = []
        for m in NO_TEXTO.finditer(texto):
            validos_span.append(m.span())
            _adicionar(res, vistos, f"{m.group(1)}-{m.group(2)}", f"página {n}", digito_ihq)
        for m in SUSPEITO_NO_TEXTO.finditer(texto):
            if not any(a <= m.start() < b for a, b in validos_span):
                res.invalidos.append(Item(m.group(0).strip(), f"página {n}"))
    if not res.casos and not res.ihqs:
        raise EntradaInvalida("Nenhum número de caso (formato 126-12345) encontrado no PDF. "
                              "Se ele for uma imagem escaneada, gere o PDF a partir do Word ou do Excel.")
    return res


def _coluna_dos_casos(ws) -> int:
    """Escolhe a coluna com mais números válidos (a planilha pode ter cabeçalho ou não)."""
    contagem: dict[int, int] = {}
    for row in ws.iter_rows():
        for cel in row:
            if cel.value is not None and normalizar(str(cel.value)):
                contagem[cel.column] = contagem.get(cel.column, 0) + 1
    if not contagem:
        raise EntradaInvalida("Nenhum número de caso (formato 126-12345) encontrado na planilha.")
    return max(contagem, key=lambda c: contagem[c])


def ler_excel(conteudo: bytes, digito_ihq: str = "7") -> ResultadoEntrada:
    try:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(conteudo), read_only=False, data_only=True)
    except Exception as e:
        raise EntradaInvalida(f"Não consegui abrir a planilha: {e}") from e
    ws = wb.worksheets[0]
    col = _coluna_dos_casos(ws)
    res, vistos = ResultadoEntrada(), set()
    primeira_valida = None
    for row in ws.iter_rows(min_col=col, max_col=col):
        cel = row[0]
        if cel.value is None or str(cel.value).strip() == "":
            continue
        local = f"linha {cel.row} ({ws.title})"
        num = normalizar(str(cel.value))
        if num:
            primeira_valida = primeira_valida or cel.row
            _adicionar(res, vistos, num, local, digito_ihq)
        elif primeira_valida is not None:  # o que vem antes do 1º número é cabeçalho
            res.invalidos.append(Item(str(cel.value).strip(), local))
    return res


def ler_lista(nome_arquivo: str, conteudo: bytes, digito_ihq: str = "7") -> ResultadoEntrada:
    if len(conteudo) > TAMANHO_MAXIMO:
        raise EntradaInvalida("Arquivo maior que 10 MB.")
    nome = (nome_arquivo or "").lower()
    if nome.endswith(".pdf") or conteudo[:5] == b"%PDF-":
        return ler_pdf(conteudo, digito_ihq)
    if nome.endswith(".xlsx") or conteudo[:2] == b"PK":
        return ler_excel(conteudo, digito_ihq)
    raise EntradaInvalida("Envie um arquivo PDF ou Excel (.xlsx).")
