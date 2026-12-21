import httpx
import pytest

from app.aplis_client import AplisClient, AplisErro, cod_requisicao, situacao_atual
from app.laudo import extrair


def cliente(handler):
    return AplisClient("https://aplis.exemplo", "u", "s", transport=httpx.MockTransport(handler))


@pytest.mark.parametrize("cmd", ["admissaoSalvar", "requisicaoCancelar", "pacienteSalvar", "exameAnteriorSalvar"])
def test_cliente_recusa_comandos_que_gravam(cmd):
    chamadas = []
    c = cliente(lambda r: chamadas.append(r) or httpx.Response(200, json={}))
    with pytest.raises(PermissionError):
        c.chamar(cmd, {})
    assert chamadas == []


def test_leitura_ok_e_formato_do_pedido():
    visto = {}

    def handler(req):
        import json
        visto.update(json.loads(req.content))
        visto["auth"] = req.headers["authorization"]
        return httpx.Response(200, json={"dat": {"sucesso": 1, "idEvento": 50}})
    assert cliente(handler).status("126-10001")["idEvento"] == 50
    assert visto["cmd"] == "requisicaoStatus" and visto["dat"] == {"codRequisicao": "126-10001"}
    assert visto["auth"].startswith("Basic ")


def test_erros_classificados():
    with pytest.raises(AplisErro) as e:
        cliente(lambda r: httpx.Response(401)).status("126-10001")
    assert e.value.codigo == 401 and not e.value.transitorio
    with pytest.raises(AplisErro) as e:
        cliente(lambda r: httpx.Response(503)).status("126-10001")
    assert e.value.transitorio
    with pytest.raises(AplisErro) as e:
        cliente(lambda r: httpx.Response(200, json={"dat": {"sucesso": 0, "msgErro": "Requisição não encontrada"}})).status("126-10001")
    assert "não encontrada" in str(e.value)


def test_cod_requisicao_vai_como_texto():
    assert cod_requisicao(" 126 - 17853 ") == "126-17853"
    with pytest.raises(ValueError):
        cod_requisicao("12617853")


def test_situacao_atual_ignora_laudo_visualizado():
    dat = {"historico": [{"id": 1, "descricao": "Admissão"}, {"id": 209, "descricao": "Imunopatologia"},
                         {"id": 11, "descricao": "Laudo Concluído (Definitivo)"},
                         {"id": 43, "descricao": "Laudo Visualizado na Web"}]}
    assert situacao_atual(dat) == "Laudo Concluído (Definitivo)"
    assert situacao_atual({"historico": []}) is None


def test_extrair_laudo():
    dat = {"patologista1": {"nome": "[PATOLOGISTA]"},
           "procedimentos": [{"topografias": [{"nome": "Pele"}, {"nome": "pele"}]}, {"topografias": [{"nome": "Mama"}]}]}
    d = extrair(dat)
    assert d.patologista == "[PATOLOGISTA]" and d.topografias == ["Pele", "Mama"]
    assert d.topografia_unica is None and "2 topografias" in d.motivo_pendencia()
    assert extrair({"procedimentos": []}).motivo_pendencia().startswith("O laudo")


def test_extrair_laudo_micro_em_html_por_topografia():
    dat = {"procedimentos": [{"topografias": [
        {"nome": "Pele", "diagnosticos": [{"titulo": "x", "laudoMicro": "<p>Linha 1</p><p>Linha&nbsp;2<br>fim</p>"}]},
        {"nome": "Mama", "diagnosticos": [{"laudoMicro": "Texto da mama"}]}]}]}
    d = extrair(dat)
    assert d.laudo_micro("Pele") == "Linha 1\nLinha 2\nfim"
    assert d.laudo_micro("mama") == "Texto da mama"
    assert d.laudo_micro("Outra") == "Linha 1\nLinha 2\nfim"
    assert extrair({"procedimentos": []}).laudo_micro(None) == ""
