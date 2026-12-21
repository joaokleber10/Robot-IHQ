from datetime import date

from robo.regras import LinhaExame, ihq_do_caso, ler_linha


def L(numero, dia, exame):
    return LinhaExame(numero, date(2026, 12, dia) if dia else None, f"{numero} {exame}")


def test_le_linha_da_tela():
    l = ler_linha("02/12/2026  726-4727  IMUNOISTOQUÍMICA INTERNA  Laudo Concluído (Definitivo)")
    assert l.numero == "726-4727" and l.data == date(2026, 12, 2) and "IMUNOISTOQU" in l.texto
    assert ler_linha("sem número") is None


def test_ihq_posterior_e_unica_e_do_caso():
    v = ihq_do_caso("126-17853", [L("126-17853", 1, "PEÇA CIRÚRGICA"), L("726-4727", 5, "IMUNOISTOQUÍMICA INTERNA")])
    assert v.ihq == "726-4727" and v.duvida is None


def test_ihq_de_outro_ano():
    linhas = [LinhaExame("126-17999", date(2026, 12, 20), "x"), LinhaExame("727-0003", date(2027, 1, 4), "IMUNOISTOQUÍMICA")]
    assert ihq_do_caso("126-17999", linhas).ihq == "727-0003"


def test_sem_ihq_ou_ihq_antiga_nao_bloqueia():
    assert ihq_do_caso("126-17853", [L("126-17853", 10, "PEÇA")]).ihq is None
    v = ihq_do_caso("126-17853", [L("126-17000", 1, "PEÇA"), L("726-4000", 3, "IMUNOISTOQUÍMICA"), L("126-17853", 10, "PEÇA")])
    assert v.ihq is None and v.duvida is None


def test_outro_exame_que_comeca_com_7_nao_conta():
    assert ihq_do_caso("126-17853", [L("126-17853", 1, "PEÇA"), L("726-4730", 5, "REVISÃO DE LÂMINA")]).ihq is None


def test_duas_biopsias_gera_duvida():
    linhas = [L("126-17853", 1, "PEÇA"), L("126-17900", 3, "BIÓPSIA"), L("726-4727", 5, "IMUNOISTOQUÍMICA")]
    v = ihq_do_caso("126-17853", linhas)
    assert v.ihq is None and "outro caso de origem" in v.duvida


def test_sem_data_do_caso_gera_duvida():
    assert ihq_do_caso("126-17853", [L("726-4727", 5, "IMUNOISTOQUÍMICA")]).duvida
