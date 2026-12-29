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


def test_entra_com_login_do_aplis_como_operador(cliente, aplis_aceita):
    r = entrar(cliente)
    assert r.status_code == 200, r.text
    assert r.json()["papel"] == "operador" and r.json()["origem"] == "aplis" and r.json()["aplis_conectado"]
    assert SENHA not in r.text
    assert cliente.put("/api/v1/config", json={}).status_code in (403, 422)
    assert cliente.get("/api/v1/usuarios").status_code == 403


def test_admins_aplis_do_env_entram_como_admin(cliente, aplis_aceita, monkeypatch):
    monkeypatch.setenv("ADMINS_APLIS", "joao.x, Maria.Lapp")
    assert entrar(cliente).json()["papel"] == "admin"
    cliente.post("/api/v1/auth/logout")
    monkeypatch.setenv("ADMINS_APLIS", "joao.x")  # tirado da lista: volta a operador no próximo login
    assert entrar(cliente).json()["papel"] == "operador"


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


def test_mesmo_usuario_com_maiusculas_nao_duplica(cliente, monkeypatch):
    monkeypatch.setattr(credenciais, "conferir_no_aplis", lambda u, s: None)
    a = entrar(cliente, usuario="maria.lapp").json()
    b = entrar(cliente, usuario="Maria.Lapp ").json()
    assert a["id"] == b["id"]


def test_muitas_senhas_erradas_bloqueiam_sem_consultar_o_aplis(cliente, monkeypatch):
    chamadas = []

    def conferir(usuario, senha):
        chamadas.append(usuario)
        raise credenciais.LoginAplisRecusado()
    monkeypatch.setattr(credenciais, "conferir_no_aplis", conferir)
    for _ in range(5):
        assert entrar(cliente, senha="errada").status_code == 401
    r = entrar(cliente, "MARIA.LAPP", senha="errada")
    assert r.status_code == 429 and "Retry-After" in r.headers and "min" in r.json()["detail"]
    assert len(chamadas) == 5  # a 6ª tentativa nem chega ao apLIS
    # outro usuário do mesmo endereço continua podendo entrar
    assert entrar(cliente, "admin", "senha-de-teste-123").status_code == 200


def test_limite_por_endereco(cliente, aplis_aceita):
    from app import limite_login
    for i in range(limite_login.MAX_POR_ENDERECO):
        entrar(cliente, f"usuario{i}", "errada")
    assert entrar(cliente).status_code == 429


def test_login_certo_zera_a_contagem(cliente, aplis_aceita):
    for _ in range(4):
        entrar(cliente, senha="errada")
    assert entrar(cliente).status_code == 200
    for _ in range(4):
        assert entrar(cliente, senha="errada").status_code == 401


def test_sair_invalida_o_cookie_mesmo_copiado(cliente, aplis_aceita):
    from app.auth import COOKIE
    entrar(cliente)
    copia = cliente.cookies.get(COOKIE)
    assert cliente.get("/api/v1/auth/eu").status_code == 200
    cliente.post("/api/v1/auth/logout")
    cliente.cookies.set(COOKIE, copia)
    assert cliente.get("/api/v1/auth/eu").status_code == 401
    cliente.cookies.clear()
    entrar(cliente)  # entrar de novo gera uma sessão nova, que vale
    assert cliente.get("/api/v1/auth/eu").status_code == 200


def test_cookie_estrito_e_seguro_com_https(cliente, aplis_aceita, monkeypatch):
    monkeypatch.setenv("COOKIE_SEGURO", "1")
    r = entrar(cliente)
    cab = r.headers["set-cookie"].lower()
    assert "httponly" in cab and "samesite=strict" in cab and "secure" in cab


def test_certificado_do_painel(tmp_path):
    from cryptography import x509
    from app.certificado import gerar
    crt, key, novo = gerar(tmp_path / "tls", ["192.168.1.174", "pc-do-robo"])
    assert novo and key.is_file()
    cert = x509.load_pem_x509_certificate(crt.read_bytes())
    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
    assert "pc-do-robo" in san.get_values_for_type(x509.DNSName)
    assert "localhost" in san.get_values_for_type(x509.DNSName)
    assert "192.168.1.174" in [str(i) for i in san.get_values_for_type(x509.IPAddress)]
    assert gerar(tmp_path / "tls")[2] is False  # não sobrescreve


def test_conta_local_com_os_dados_do_apLIS_roda_lista_real(logado, aplis_aceita, monkeypatch):
    """Admin criado no .env com o mesmo usuário e senha do apLIS: no modo real, a lista usa esse login."""
    credenciais._memoria.clear()  # logins de outros testes ficam na memória do processo
    monkeypatch.setenv("ROBO_MODO", "real")
    monkeypatch.delenv("APLIS_USUARIO", raising=False)
    monkeypatch.delenv("APLIS_SENHA", raising=False)
    r = logado.post("/api/v1/usuarios", json={"nome": "maria.lapp", "senha": SENHA, "papel": "admin"})
    assert r.status_code == 201, r.text
    assert entrar(logado).status_code == 200  # conta local; a senha também vale no apLIS
    ex = logado.post("/api/v1/execucoes/avulsa", json={"original": "126-12345"}).json()
    r = logado.post(f"/api/v1/execucoes/{ex['id']}/iniciar")
    assert r.status_code == 200, r.text
    assert r.json()["aplis_usuario"] == "maria.lapp"
    logado.post(f"/api/v1/execucoes/{ex['id']}/cancelar")


def test_conta_local_que_o_apLIS_recusa_continua_entrando(logado, aplis_aceita, monkeypatch):
    monkeypatch.setenv("ROBO_MODO", "real")
    monkeypatch.delenv("APLIS_USUARIO", raising=False)
    monkeypatch.delenv("APLIS_SENHA", raising=False)
    logado.post("/api/v1/usuarios", json={"nome": "ana.local", "senha": "outra-senha-1", "papel": "operador"})
    assert entrar(logado, "ana.local", "outra-senha-1").status_code == 200


def test_robo_reiniciado_pede_para_entrar_de_novo(cliente, aplis_aceita, monkeypatch):
    monkeypatch.setenv("ROBO_MODO", "real")
    monkeypatch.delenv("APLIS_USUARIO", raising=False)
    monkeypatch.delenv("APLIS_SENHA", raising=False)
    entrar(cliente)
    credenciais._memoria.clear()  # como se a API tivesse reiniciado com o cookie ainda válido
    ex = cliente.post("/api/v1/execucoes/avulsa", json={"original": "126-12345"}).json()
    r = cliente.post(f"/api/v1/execucoes/{ex['id']}/iniciar")
    assert r.status_code == 409 and "Sair e entre de novo" in r.json()["detail"]
