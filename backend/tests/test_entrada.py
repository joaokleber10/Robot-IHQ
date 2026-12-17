import pytest

from app.entrada import EntradaInvalida, ler_lista, normalizar

from .util import excel, pdf_com_paginas


def test_pdf_no_formato_do_laboratorio_ignora_ihqs():
    pag1 = [" ".join(f"126-{n}" for n in range(10001 + 10 * l, 10011 + 10 * l)) for l in range(3)]
    pag2 = [" ".join(f"726-{n}" for n in range(1001 + 10 * l, 1011 + 10 * l)) for l in range(3)]
    res = ler_lista("Imunos a abrir.pdf", pdf_com_paginas([pag1, pag2]))
    assert [c.numero for c in res.casos][:3] == ["126-10001", "126-10002", "126-10003"]
    assert len(res.casos) == 30 and len(res.ihqs) == 30
    assert all(c.local == "página 1" for c in res.casos)
    assert any("IHQ" in a for a in res.avisos())


def test_pdf_ignora_datas_telefones_e_marca_duplicados():
    pdf = pdf_com_paginas([["Lista de 17-12-2026 tel 83-99999", "126-10001 126-17853", "126-10001 126-33"]])
    res = ler_lista("lista.pdf", pdf)
    assert [c.numero for c in res.casos] == ["126-10001", "126-17853"]
    assert [d.numero for d in res.duplicados] == ["126-10001"]
    assert any("126-33" in i.numero for i in res.invalidos)


def test_excel_com_cabecalho_e_coluna_certa():
    xls = excel([["Relação de casos"], ["Data", "Caso", "Obs"], ["17/12", "126-10001", "a"],
                 ["17/12", " 126 - 10002 ", ""], ["17/12", "726-1001", ""], ["17/12", "abc", ""]])
    res = ler_lista("casos.xlsx", xls)
    assert [c.numero for c in res.casos] == ["126-10001", "126-10002"]
    assert res.casos[0].local.startswith("linha 3")
    assert [i.numero for i in res.ihqs] == ["726-1001"]


def test_arquivo_de_outro_tipo_e_recusado():
    with pytest.raises(EntradaInvalida):
        ler_lista("lista.docx", b"PK\x03\x04qualquer")


def test_pdf_sem_numeros():
    with pytest.raises(EntradaInvalida):
        ler_lista("vazio.pdf", pdf_com_paginas([["nada aqui"]]))


@pytest.mark.parametrize("entrada,saida", [("126-10001", "126-10001"), (" 126 - 17853 ", "126-17853"),
                                           ("126-33", None), ("12-3385", None), ("126-1234567", None)])
def test_normalizar(entrada, saida):
    assert normalizar(entrada) == saida


def test_virada_de_ano_127_e_727():
    pdf = pdf_com_paginas([["126-17999 127-00012 127-00013", "726-4999 727-0001 526-1234"]])
    res = ler_lista("lista.pdf", pdf)
    assert [c.numero for c in res.casos] == ["126-17999", "127-00012", "127-00013"]
    assert [i.numero for i in res.ihqs] == ["726-4999", "727-0001"]
    assert [o.numero for o in res.outros] == ["526-1234"]


def test_prefixo_do_ano():
    from app.entrada import prefixo_do_ano
    assert prefixo_do_ano("7", 2026) == "726" and prefixo_do_ano("1", 2027) == "127"
