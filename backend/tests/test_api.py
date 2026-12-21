from .util import pdf_com_paginas

V = "/api/v1"


def enviar(c, linhas=None, nome="lista.pdf"):
    linhas = linhas or [["126-10001 126-10002 126-10003"], ["726-1001"]]
    return c.post(f"{V}/listas", files={"arquivo": (nome, pdf_com_paginas(linhas), "application/pdf")})


def test_rotas_exigem_login(cliente):
    assert cliente.get(f"{V}/execucoes").status_code == 401
    assert cliente.get(f"{V}/docs").status_code == 401
    assert cliente.get(f"{V}/health").json()["modo"] == "simulacao"


def test_login_errado(cliente):
    assert cliente.post(f"{V}/auth/login", json={"usuario": "admin", "senha": "errada"}).status_code == 401


def test_cookie_httponly(cliente):
    r = cliente.post(f"{V}/auth/login", json={"usuario": "admin", "senha": "senha-de-teste-123"})
    assert "httponly" in r.headers["set-cookie"].lower()


def test_fluxo_lista_conferencia_e_inicio(logado):
    r = enviar(logado)
    assert r.status_code == 201, r.text
    ex = r.json()
    assert ex["status"] == "conferencia" and ex["contadores"]["total"] == 3
    assert any("IHQ" in a for a in ex["avisos"])
    assert ex["casos"][0]["anticorpos"][0] == "P63"

    r = logado.post(f"{V}/execucoes/{ex['id']}/casos", json={"original": "126-10004"})
    assert r.json()["contadores"]["total"] == 4
    assert logado.post(f"{V}/execucoes/{ex['id']}/casos", json={"original": "126-10004"}).status_code == 409
    assert logado.post(f"{V}/execucoes/{ex['id']}/casos", json={"original": "12-1"}).status_code == 422
    r726 = logado.post(f"{V}/execucoes/{ex['id']}/casos", json={"original": "726-4727"})
    assert r726.status_code == 422 and "IHQ" in r726.text
    assert logado.post(f"{V}/execucoes/{ex['id']}/casos", json={"original": "127-00001"}).status_code == 200
    caso_id = r.json()["casos"][0]["id"]
    assert logado.delete(f"{V}/execucoes/{ex['id']}/casos/{caso_id}").json()["contadores"]["total"] == 4

    assert logado.post(f"{V}/execucoes/{ex['id']}/iniciar").json()["status"] == "na_fila"
    # só uma execução ativa por vez (RNF-04)
    outra = enviar(logado).json()
    assert logado.post(f"{V}/execucoes/{outra['id']}/iniciar").status_code == 409
    # lista não muda depois de iniciar
    assert logado.post(f"{V}/execucoes/{ex['id']}/casos", json={"original": "126-10009"}).status_code == 409
    assert logado.get(f"{V}/execucoes/ativa").json()["id"] == ex["id"]
    assert logado.post(f"{V}/execucoes/{ex['id']}/pausar").status_code == 200
    hist = logado.get(f"{V}/execucoes", params={"caso": "10002"}).json()
    assert {h["id"] for h in hist} == {ex["id"], outra["id"]}


def test_lista_so_com_ihqs_e_recusada(logado):
    r = enviar(logado, [["726-1001 726-1002"]])
    assert r.status_code == 422


def test_relatorio_csv(logado):
    ex = enviar(logado).json()
    r = logado.get(f"{V}/execucoes/{ex['id']}/relatorio.csv")
    assert r.status_code == 200 and "caso_origem;ihq;situacao" in r.text and "126-10001" in r.text


def test_config_so_admin_altera(logado):
    cfg = logado.get(f"{V}/config").json()
    assert "P63" in cfg["painel_anticorpos"]
    cfg["painel_anticorpos"] = ["P63", "Ki-67", " "]
    assert logado.put(f"{V}/config", json=cfg).json()["painel_anticorpos"] == ["P63", "Ki-67"]
    logado.post(f"{V}/usuarios", json={"nome": "operador1", "senha": "operador-123", "papel": "operador"})
    logado.post(f"{V}/auth/logout")
    logado.post(f"{V}/auth/login", json={"usuario": "operador1", "senha": "operador-123"})
    assert logado.put(f"{V}/config", json=cfg).status_code == 403
    assert logado.get(f"{V}/usuarios").status_code == 403
    assert logado.get(f"{V}/config").status_code == 200


def test_cors_so_para_origem_configurada(cliente):
    ok = cliente.options(f"{V}/auth/login", headers={"Origin": "http://painel.lab:8080", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "http://painel.lab:8080"
    assert ok.headers.get("access-control-allow-credentials") == "true"
    nao = cliente.options(f"{V}/auth/login", headers={"Origin": "http://intruso", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in nao.headers


def test_api_serve_o_painel_compilado(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<html>painel</html>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    monkeypatch.setenv("PAINEL_DIR", str(tmp_path))
    from fastapi.testclient import TestClient
    from app.main import criar_app
    c = TestClient(criar_app())
    assert "painel" in c.get("/").text
    assert "painel" in c.get("/execucao/3").text          # rota do React
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/api/v1/nao-existe").status_code == 404
    assert c.get("/api/v1/health").json()["ok"] is True
    assert "painel" in c.get("/../../etc/passwd").text   # nunca sai da pasta
