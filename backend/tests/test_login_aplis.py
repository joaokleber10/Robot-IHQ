"""Login do painel com o usuário e a senha do apLIS (decisão do João, 18/12)."""
import json

import pytest
from sqlmodel import Session

from app import credenciais
from app.db import get_engine
from app.models import Execucao

SENHA = "senha-do-aplis-9"


@pytest.fixture
def aplis_aceita(monkeypatch):
    def conferir(usuario, senha):
        if (usuario, senha) != ("maria.lapp", SENHA):
            raise credenciais.LoginAplisRecusado()
    monkeypatch.setattr(credenciais, "conferir_no_aplis", conferir)


def entrar(c, usuario="maria.lapp", senha=SENHA):
    return c.post("/api/v1/auth/login", json={"usuario": usuario, "senha": senha})


def test_entra_com_login_do_aplis_e_vira_operador(cliente, aplis_aceita):
    r = entrar(cliente)
    assert r.status_code == 200, r.text
    assert r.json()["papel"] == "operador" and r.json()["origem"] == "aplis" and r.json()["aplis_conectado"]
    assert SENHA not in r.text


def test_senha_errada_do_aplis(cliente, aplis_aceita):
    assert entrar(cliente, senha="errada").status_code == 401


def test_aplis_fora_do_ar(cliente, monkeypatch):
    def fora(u, s):
        raise credenciais.AplisIndisponivel("sem resposta")
    monkeypatch.setattr(credenciais, "conferir_no_aplis", fora)
    assert entrar(cliente).status_code == 503


def test_admin_local_nao_vai_ao_aplis(cliente, monkeypatch):
    monkeypatch.setattr(credenciais, "conferir_no_aplis", lambda u, s: pytest.fail("não devia consultar o apLIS"))
    assert entrar(cliente, "admin", "senha-de-teste-123").status_code == 200
    assert entrar(cliente, "admin", "errada").status_code == 401


def test_lista_real_leva_o_login_cifrado_e_apaga_ao_cancelar(cliente, aplis_aceita, monkeypatch):
    monkeypatch.setenv("ROBO_MODO", "real")
    monkeypatch.delenv("APLIS_USUARIO", raising=False)
    entrar(cliente)
    ex = cliente.post("/api/v1/execucoes/avulsa", json={"original": "126-12345"}).json()
    r = cliente.post(f"/api/v1/execucoes/{ex['id']}/iniciar")
    assert r.status_code == 200, r.text
    assert r.json()["aplis_usuario"] == "maria.lapp" and "aplis_credencial" not in r.text and SENHA not in r.text
    with Session(get_engine()) as s:
        e = s.get(Execucao, ex["id"])
        assert e.aplis_credencial and SENHA not in e.aplis_credencial  # gravada só cifrada
        assert credenciais.decifrar(e.aplis_credencial) == ("maria.lapp", SENHA)
    cliente.post(f"/api/v1/execucoes/{ex['id']}/cancelar")


def test_lista_real_sem_login_do_aplis_e_recusada(logado, monkeypatch):
    monkeypatch.setenv("ROBO_MODO", "real")
    monkeypatch.delenv("APLIS_USUARIO", raising=False)
    monkeypatch.delenv("APLIS_SENHA", raising=False)
    ex = logado.post("/api/v1/execucoes/avulsa", json={"original": "126-12345"}).json()
    r = logado.post(f"/api/v1/execucoes/{ex['id']}/iniciar")
    assert r.status_code == 409 and "apLIS" in r.json()["detail"]


def test_sair_esquece_o_login_do_aplis(cliente, aplis_aceita):
    uid = entrar(cliente).json()["id"]
    assert credenciais.da_sessao(uid)
    cliente.post("/api/v1/auth/logout")
    assert credenciais.da_sessao(uid) is None


def test_cifra_nao_abre_com_outro_segredo(monkeypatch):
    token = credenciais.cifrar("u", "s")
    monkeypatch.setenv("SESSION_SECRET", "y" * 40)
    assert credenciais.decifrar(token) is None
    assert json.dumps(token).find('"s"') == -1


def test_robo_usa_o_login_da_lista_com_perfil_proprio(monkeypatch, tmp_path):
    monkeypatch.setenv("ROBO_MODO", "real")
    monkeypatch.setenv("APLIS_USUARIO", "joao.env")
    monkeypatch.setenv("APLIS_SENHA", "x")
    from app.config import get_settings
    from robo.worker import fabrica_padrao
    exe = fabrica_padrao(get_settings())({"base_url": "https://aplis.teste", "seletores": {},
                                          "_aplis_credencial": credenciais.cifrar("maria.lapp", SENHA)})
    assert exe._usuario == "maria.lapp" and exe._senha == SENHA
    assert exe._perfil.name == "usuario-maria.lapp"


def test_credencial_apagada_quando_a_lista_termina():
    from app import servicos as sv
    from app.config import get_settings
    from app.models import StatusExecucao
    from robo.executor import Simulador
    from robo.worker import Worker
    with Session(get_engine()) as s:
        ex = sv.criar_execucao(s, "maria.lapp", None, [("126-10001", None)], ["P63"], "simulacao")
        ex.status, ex.aplis_credencial = StatusExecucao.na_fila, credenciais.cifrar("maria.lapp", SENHA)
        s.add(ex)
        s.commit()
        ex_id = ex.id
    w = Worker(get_settings(), lambda cfg: Simulador(espera_s=0))
    for _ in range(40):
        w.ciclo()
    with Session(get_engine()) as s:
        e = s.get(Execucao, ex_id)
        assert e.status == StatusExecucao.concluida and e.aplis_credencial is None


@pytest.mark.parametrize("resposta, esperado", [
    (lambda r: __import__("httpx").Response(401), credenciais.LoginAplisRecusado),
    (lambda r: __import__("httpx").Response(200, text="<html>login</html>"), credenciais.AplisIndisponivel),
    (lambda r: __import__("httpx").Response(404, text="não achei"), credenciais.AplisIndisponivel),
    (lambda r: __import__("httpx").Response(200, json={"dat": {"sucesso": 0, "codErro": 3, "msgErro": "não existe"}}),
     None),
])
def test_so_resposta_do_apLIS_com_codErro_aceita_o_login(monkeypatch, resposta, esperado):
    import httpx
    from app import aplis_client
    original = aplis_client.AplisClient.__init__

    def init(self, base, u, s, timeout=30.0, **kw):
        original(self, base, u, s, timeout=timeout, transport=httpx.MockTransport(resposta))
    monkeypatch.setattr(aplis_client.AplisClient, "__init__", init)
    if esperado is None:
        credenciais.conferir_no_aplis("maria.lapp", SENHA)
    else:
        with pytest.raises(esperado):
            credenciais.conferir_no_aplis("maria.lapp", SENHA)


def test_aplis_admins_entra_como_administrador(cliente, aplis_aceita, monkeypatch):
    assert entrar(cliente).json()["papel"] == "operador"
    monkeypatch.setenv("APLIS_ADMINS", "Maria.Lapp, outra")
    from app.config import get_settings
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    assert entrar(cliente).json()["papel"] == "admin"


def test_aplis_admins_asterisco_da_admin_a_todos(cliente, aplis_aceita, monkeypatch):
    monkeypatch.setenv("APLIS_ADMINS", "*")
    from app.config import get_settings
    if hasattr(get_settings, "cache_clear"):
        get_settings.cache_clear()
    assert entrar(cliente).json()["papel"] == "admin"
