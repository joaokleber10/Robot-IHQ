"""Executor das telas contra uma página falsa que imita a estrutura mapeada do apLIS (sem rede).

Roda só onde houver Chromium (CHROMIUM_PATH ou o do Playwright)."""
import os
import re
from pathlib import Path

import pytest

from robo.aplis_telas import AplisTelas
from robo.erros import ErroRobo

def _achar_chromium() -> str | None:
    if os.environ.get("CHROMIUM_PATH"):
        return os.environ["CHROMIUM_PATH"]
    try:  # Chromium instalado por "playwright install chromium" (Windows, Mac, Linux)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            caminho = p.chromium.executable_path
        if caminho and Path(caminho).exists():
            return caminho
    except Exception:  # noqa: BLE001
        pass
    return "/usr/bin/google-chrome" if Path("/usr/bin/google-chrome").exists() else None


CHROME = _achar_chromium()

PAGINA = """<html><body>
<input id="CodBarra" onkeydown="if(event.key==='Enter'){document.getElementById('req').value=this.value}">
<label>Requisição</label><input id="req">
<ul class="menuLeft"><li class="rev"><a href="#" onclick="document.getElementById('rv').style.display='block'">Revisão Interna / Exame Complementar</a></li></ul>
<img class="pac-ant" src="" width="10" height="10" onclick="document.getElementById('ea').style.display='block'">
<div id="ea" class="ui-dialog" style="display:none"><button class="ui-dialog-titlebar-close" onclick="this.parentNode.style.display='none'">x</button>
  <ul>LINHAS</ul></div>
</body></html>"""


def executor(tmp_path, linhas):
    html = PAGINA.replace("LINHAS", "".join(f'<li class="req"><div class="req">{l}</div></li>' for l in linhas))
    import json
    cfg = json.loads((Path(__file__).parents[1] / "config.padrao.json").read_text(encoding="utf-8"))
    cfg["base_url"] = "http://aplis.teste"
    cfg["tempo_espera_ms"] = 3000
    exe = AplisTelas(cfg, "u", "s", tmp_path / "perfil", headless=True, executavel=CHROME)
    from playwright.sync_api import sync_playwright
    exe._pw = sync_playwright().start()
    exe._ctx = exe._pw.chromium.launch_persistent_context(str(tmp_path / "perfil"), headless=True,
                                                         executable_path=CHROME, args=["--no-sandbox"])
    exe._ctx.route("**/*", lambda r: r.fulfill(body=html, content_type="text/html; charset=utf-8"))
    exe.page = exe._ctx.new_page()
    return exe


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_acha_ihq_nos_exames_anteriores(tmp_path):
    exe = executor(tmp_path, ["01/12/2026 126-17853 PEÇA CIRÚRGICA COMPLEXA Laudo Concluído",
                              "05/12/2026 726-4727 IMUNOISTOQUÍMICA INTERNA Laudo Concluído (Definitivo)"])
    try:
        assert exe.buscar_ihq_existente("126-17853") == "726-4727"
    finally:
        exe.fechar()


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_duvida_vira_conferir(tmp_path):
    exe = executor(tmp_path, ["01/12/2026 126-17853 PEÇA", "03/12/2026 126-17900 BIÓPSIA",
                              "05/12/2026 726-4727 IMUNOISTOQUÍMICA INTERNA"])
    try:
        with pytest.raises(ErroRobo) as e:
            exe.buscar_ihq_existente("126-17853")
        assert e.value.tipo == "conferir"
    finally:
        exe.fechar()


PAGINA_MICRO = """<html><body>
<input id="CodBarra" onkeydown="if(event.key==='Enter'){document.getElementById('CodRequisicao').value=this.value}">
<input id="CodRequisicao">
<ul><li title="1 - 92 - P63">1 - 92 - P63</li></ul>
<div id="divBtnImuno" class="mic-btn" title="Diagnóstico de Imunoistoquímica"
     onclick="document.getElementById('dlg').style.display='block'">gota</div>
<div id="dlg" class="ui-dialog" style="display:none">
  <span>Diagnóstico Anticorpo</span><button class="ui-dialog-titlebar-close"
    onclick="document.getElementById('dlg').style.display='none'">x</button>
  <div id="divImuno"><table>LINHAS</table></div>
  <ul id="sug" class="ui-menu" style="display:none"></ul>
  <div class="ui-dialog-buttonpane"><button id="ihq_sal" title="Salvar" onclick="salvar()">ok</button></div>
</div>
<script>
const OPCOES = ["Negativo", "Positivo forte", "Positivo"];
let campoAtual = null;
window.salvo = null;
document.addEventListener('input', e => {
  if (!e.target.classList.contains('int')) return;
  campoAtual = e.target;
  const ul = document.getElementById('sug'); ul.innerHTML = '';
  OPCOES.filter(o => o.toLowerCase().startsWith(e.target.value.toLowerCase())).forEach(o => {
    const li = document.createElement('li'); li.className = 'ui-menu-item'; li.textContent = o;
    li.onclick = () => { campoAtual.value = o; ul.style.display = 'none'; };
    ul.appendChild(li);
  });
  ul.style.display = 'block';
});
function salvar() {
  window.salvo = [...document.querySelectorAll('#divImuno input.int')].map(i => i.value);
  document.getElementById('dlg').style.display = 'none';
}
</script>
</body></html>"""


def executor_micro(tmp_path, anticorpos):
    linhas = "".join(f'<tr idlamina="{i}"><td>{i}</td><td>{a}</td><td></td><td></td><td><input class="clo" value="x">'
                     f'</td><td><input class="int ui-autocomplete-input"></td></tr>' for i, a in enumerate(anticorpos, 1))
    html = PAGINA_MICRO.replace("LINHAS", linhas)
    exe = executor(tmp_path, [])
    exe._ctx.unroute("**/*")
    exe._ctx.route("**/*", lambda r: r.fulfill(body=html, content_type="text/html; charset=utf-8"))
    return exe


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_interpretacao_primeira_negativa_demais_positivas(tmp_path):
    exe = executor_micro(tmp_path, ["P63", "S100", "CK7"])
    try:
        assert exe.marcar_interpretacao("726-5143", "Negativo", "Positivo") == 3
        assert exe.page.evaluate("window.salvo") == ["Negativo", "Positivo", "Positivo"]
    finally:
        exe.fechar()


PAGINA_UNIDADE = """<html><body>
<div id="u" class="ui-dialog"><span>Selecione a sua Unidade</span>
  <select><option selected>LAPP</option></select>
  <div class="ui-dialog-buttonpane"><button title="OK" onclick="document.getElementById('u').style.display='none'">v</button></div>
</div>
<input id="CodBarra"></body></html>"""


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_confirma_unidade_lapp(tmp_path):
    exe = executor(tmp_path, [])
    exe._ctx.unroute("**/*")
    exe._ctx.route("**/*", lambda r: r.fulfill(body=PAGINA_UNIDADE, content_type="text/html; charset=utf-8"))
    try:
        exe._area("admissao")
        assert exe._modal() is None
    finally:
        exe.fechar()


PAGINA_LOGIN = """<html><body>
<input id="login"><input id="senha" type="text">
<button onclick="if(window.real==='s3nh@'){location.href='/areas/admissao/inicio.php'}">Enviar</button>
<script>
window.real = '';
document.getElementById('senha').addEventListener('keydown', e => {
  if (e.key.length === 1) { window.real += e.key; e.preventDefault(); e.target.value += '•'; }
});
</script></body></html>"""


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_login_digita_senha_tecla_por_tecla(tmp_path, monkeypatch):
    monkeypatch.delenv("APLIS_LOGIN_MANUAL", raising=False)
    exe = executor(tmp_path, [])
    exe._senha = "s3nh@"
    exe._ctx.unroute("**/*")
    exe._ctx.route("**/*", lambda r: r.fulfill(
        body=PAGINA_LOGIN if "/areas/" not in r.request.url else "<html><body>ok</body></html>",
        content_type="text/html; charset=utf-8"))
    try:
        exe._login()
        assert "/areas/" in exe.page.url
    finally:
        exe.fechar()


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_sessao_expirada_faz_login_de_novo(tmp_path, monkeypatch):
    monkeypatch.delenv("APLIS_LOGIN_MANUAL", raising=False)
    exe = executor(tmp_path, [])
    exe._senha = "s3nh@"
    estado = {"logado": False}

    def rota(r):
        url = r.request.url
        if "/areas/" in url and (estado["logado"] or "ok=1" in url):
            estado["logado"] = True
            r.fulfill(body='<html><body><input id="CodBarra"></body></html>', content_type="text/html; charset=utf-8")
        elif "/areas/" in url:  # sem sessão o apLIS devolve para a tela de login
            r.fulfill(body="<html><body><script>location.replace('/')</script></body></html>",
                      content_type="text/html; charset=utf-8")
        else:
            r.fulfill(body=PAGINA_LOGIN.replace("inicio.php'", "inicio.php?ok=1'"), content_type="text/html; charset=utf-8")
    exe._ctx.unroute("**/*")
    exe._ctx.route("**/*", rota)
    try:
        exe._area("admissao")
        assert "/areas/admissao" in exe.page.url
    finally:
        exe.fechar()


PAGINA_DIAG = """<html><body>
<input id="CodBarra" onkeydown="if(event.key==='Enter'){document.getElementById('req').value=this.value}">
<label>Requisição</label><input id="req">
<input id="DesDiagnostico" class="ui-autocomplete-input">
<div id="divLaudoMicro" contenteditable="true" class="hasRichtext ui-autocomplete-input" style="min-height:40px"></div>
<button id="btnGravar" title="Gravar diagnóstico (alt+G)" onclick="window.gravado = {
  diag: document.getElementById('DesDiagnostico').value,
  laudo: document.getElementById('divLaudoMicro').innerText}">ok</button>
<ul id="sug" style="display:none"></ul>
<script>
const DIAGS = ['1CEC - Carcinoma de Células Escamosas\\nCarcinoma de células e...', '2CEC - Carcinoma de Células Escamosas',
  '3CEC IN-SIT - Carcinoma de Células Escamosas In Situ\\nx', '4CEC IN-SIT - Carcinoma de Células Escamosas In Situ'];
const MODELOS = ['@Geral', '@Pele', '@Mama', '@IHQ-Geral'];
const ul = document.getElementById('sug');
function lista(itens, escolher) {
  ul.innerHTML = '';
  itens.forEach(o => { const li = document.createElement('li'); li.className = 'ui-menu-item'; li.textContent = o;
    li.onclick = () => { escolher(o); ul.style.display = 'none'; }; ul.appendChild(li); });
  ul.style.display = itens.length ? 'block' : 'none';
}
document.getElementById('DesDiagnostico').addEventListener('input', e => {
  const t = e.target.value.toLowerCase();
  lista(DIAGS.filter(d => d.toLowerCase().includes(t)), o => { e.target.value = 'Carcinoma de Células Escamosas'; window.diagEscolhido = o; });
});
const ed = document.getElementById('divLaudoMicro');
ed.addEventListener('input', () => {
  const m = ed.innerText.match(/@([\\w-]*)$/);
  if (!m) { ul.style.display = 'none'; return; }
  lista(MODELOS.filter(x => x.toLowerCase().startsWith('@' + m[1].toLowerCase())), o => {
    ed.innerText = ed.innerText.replace(/@[\\w-]*$/, 'O perfil imuno-histoquímico é compatível com o diagnóstico de []');
    const r = document.createRange(); r.selectNodeContents(ed); r.collapse(false);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r); ed.focus();
  });
});
</script>
</body></html>"""


@pytest.mark.skipif(not CHROME, reason="sem Chromium")
def test_diagnostico_e_laudo_microscopico(tmp_path):
    exe = executor(tmp_path, [])
    exe._ctx.unroute("**/*")
    exe._ctx.route("**/*", lambda r: r.fulfill(body=PAGINA_DIAG, content_type="text/html; charset=utf-8"))
    try:
        laudo = "Carcinoma espinocelular bem diferenciado.\nMargens livres."
        assert exe.preencher_diagnostico("726-5143", "2 - CEC", "@IHQ-Geral", laudo) is True
        g = exe.page.evaluate("window.gravado")
        assert g["diag"] == "Carcinoma de Células Escamosas"
        assert exe.page.evaluate("window.diagEscolhido") == "2CEC - Carcinoma de Células Escamosas"
        assert "compatível com o diagnóstico de:" in g["laudo"] and "[]" not in g["laudo"]
        assert "Carcinoma espinocelular bem diferenciado." in g["laudo"] and "Margens livres." in g["laudo"]
        assert g["laudo"].index("compatível") < g["laudo"].index("Carcinoma")
        assert re.search(r"diagnóstico de:\n\s*\n\s*Carcinoma", g["laudo"]), repr(g["laudo"])
        # refeita: já está tudo lá, não grava de novo
        exe.page.evaluate("window.gravado = null")
        assert exe.preencher_diagnostico("726-5143", "2 - CEC", "@IHQ-Geral", laudo) is False
        assert exe.page.evaluate("window.gravado") is None
    finally:
        exe.fechar()
