"""Executor real: lê pela API (somente leitura) e opera as telas do apLIS com Playwright.

SEGURANÇA
- Só é usado com ROBO_MODO=real. O worker pede confirmação no painel antes de
  cada etapa que grava (criar IHQ, mudar status, salvar). Sem confirmação, nada é gravado.
- Os seletores ficam no config.json e PRECISAM ser calibrados com o João
  acompanhando, numa requisição de teste, antes do uso em casos reais.
"""
from __future__ import annotations

import json
import logging
import os
import re
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from app.aplis_client import AplisClient, AplisErro, situacao_atual
from app.laudo import DadosLaudo, extrair

from .erros import ErroRobo
from .regras import ihq_do_caso, ler_linha

log = logging.getLogger("robo_ihq.telas")
FECHAR = "[class*='close' i], [title*='echar' i], .fa-times, .fa-xmark"
SUGESTOES = ("li:visible, .dropdown-item:visible, .ui-menu-item:visible, [role='option']:visible, "
             ".autocomplete-suggestion:visible, .tt-suggestion:visible")


def sem_acento(s: str | None) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower().strip()


def xpath_literal(s: str) -> str:
    if "'" not in s:
        return f"'{s}'"
    if '"' not in s:
        return f'"{s}"'
    return "concat(" + ", \"'\", ".join(f"'{p}'" for p in s.split("'")) + ")"


class AplisTelas:
    real = True

    def __init__(self, cfg: dict, usuario: str, senha: str, perfil_dir: Path, headless: bool = True,
                 executavel: str | None = None):
        if not usuario or not senha:
            raise ErroRobo("login", "APLIS_USUARIO e APLIS_SENHA não estão configurados no .env do servidor.")
        self.cfg, self.sel = cfg, cfg["seletores"]
        self.espera = int(cfg.get("tempo_espera_ms", 15000))
        self._usuario, self._senha = usuario, senha
        self._perfil, self._headless, self._exe = perfil_dir, headless, executavel
        self._pw = self._ctx = self.page = None
        self._api: AplisClient | None = None
        self._aberta: tuple[str, str] | None = None  # (área, requisição) aberta na tela

    # ------------------------------------------------------------------ ciclo de vida

    def abrir(self) -> None:
        from playwright.sync_api import sync_playwright
        self._api = AplisClient(self.cfg["base_url"], self._usuario, self._senha)
        self._perfil.mkdir(parents=True, exist_ok=True)
        self._pw = sync_playwright().start()
        self._ctx = self._pw.chromium.launch_persistent_context(
            str(self._perfil), headless=self._headless, executable_path=self._exe,
            locale="pt-BR", timezone_id="America/Fortaleza", viewport={"width": 1440, "height": 900})
        self._ctx.set_default_timeout(self.espera)
        self.page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        self._login()

    def fechar(self) -> None:
        for fn in (lambda: self._api and self._api.close(), lambda: self._ctx and self._ctx.close(),
                   lambda: self._pw and self._pw.stop()):
            try:
                fn()
            except Exception:  # noqa: BLE001
                pass
        self._pw = self._ctx = self.page = self._api = None
        self._aberta = None

    def capturar(self, destino: Path) -> bool:
        if not self.page:
            return False
        try:
            destino.parent.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=str(destino), full_page=False)
            return True
        except Exception:  # noqa: BLE001
            return False

    # ------------------------------------------------------------------ leitura pela API

    def _chamar_api(self, fn, *args):
        try:
            return fn(*args)
        except AplisErro as e:
            if e.codigo == 401:
                raise ErroRobo("login", str(e)) from e
            raise ErroRobo("aplis", str(e), transitorio=e.transitorio) from e

    def validar_origem(self, original: str) -> None:
        try:
            self._api.status(original)
        except AplisErro as e:
            if e.codigo == 401:
                raise ErroRobo("login", str(e)) from e
            if e.transitorio:
                raise ErroRobo("aplis", str(e), transitorio=True) from e
            raise ErroRobo("nao_encontrado", f"{original}: {e}") from e

    def ler_laudo(self, original: str) -> DadosLaudo:
        return extrair(self._chamar_api(self._api.resultado, original))

    def status_atual(self, ihq: str) -> str:
        dat = self._chamar_api(self._api.status, ihq)
        atual = situacao_atual(dat)
        if not atual:
            raise ErroRobo("aplis", f"O histórico da {ihq} veio vazio na API.")
        return atual

    # ------------------------------------------------------------------ utilidades de tela

    def _esperar(self) -> None:
        from playwright.sync_api import TimeoutError as PWTimeout
        try:
            self.page.wait_for_load_state("networkidle", timeout=self.espera)
        except PWTimeout:
            pass
        try:
            self.page.get_by_text("Aguarde", exact=False).first.wait_for(state="hidden", timeout=self.espera)
        except PWTimeout:
            raise ErroRobo("tempo", "O apLIS ficou em \"Aguarde...\" além do tempo limite.", transitorio=True)

    def _au(self) -> str:
        return parse_qs(urlparse(self.page.url).query).get("au", [""])[0]

    def _area(self, area: str) -> None:
        url = f"{self.cfg['base_url']}/areas/{area}/inicio.php" + (f"?au={self._au()}" if self._au() else "")
        self.page.goto(url)
        self._esperar()
        self.page.wait_for_timeout(300)
        if "/areas/" not in self.page.url:  # a sessão do apLIS caiu: entra de novo e volta para a área
            log.info("Sessão do apLIS expirou; fazendo login de novo.")
            self._login()
            self._fechar_avisos()
            self.page.goto(url)
            self._esperar()
        self._fechar_avisos()  # ex.: "Selecione a sua Unidade" ao reabrir o navegador
        self._aberta = None

    def _modal(self):
        loc = self.page.locator(self.sel["modal_visivel"])
        for i in range(loc.count() - 1, -1, -1):
            try:
                if loc.nth(i).is_visible():
                    return loc.nth(i)
            except Exception:  # noqa: BLE001
                continue
        return None

    def _clicar_visivel(self, seletor: str, nome: str) -> None:
        loc = self.page.locator(seletor)
        for i in range(loc.count()):
            item = loc.nth(i)
            # Itens do fim do menu lateral (ex.: Revisão Interna) só aparecem rolando o menu.
            try:
                item.evaluate("e => e.scrollIntoView({block: 'center'})")
                self.page.wait_for_timeout(200)
            except Exception:  # noqa: BLE001
                pass
            if item.is_visible():
                item.click()
                self._esperar()
                return
        raise ErroRobo("tela", f"\"{nome}\" não encontrado na tela.")

    def _fechar_modal(self, m) -> None:
        try:
            m.locator(self.sel.get("fechar_modal", FECHAR)).first.click(timeout=3000)
        except Exception:  # noqa: BLE001
            self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(400)

    def _fechar_avisos(self) -> None:
        for _ in range(3):
            m = self._modal()
            if not m:
                return
            txt = sem_acento(m.inner_text())
            if "selecione a sua unidade" in txt:
                # Mapeado em 18/12: ao reabrir o navegador o apLIS pode pedir a unidade. Só confirma se a
                # unidade configurada (LAPP) já estiver escolhida; senão para e pede ajuda.
                unidade = sem_acento(self.cfg.get("unidade", "LAPP"))
                escolhida = m.evaluate("e => [...e.querySelectorAll('select')].map(s => s.options[s.selectedIndex]"
                                       "?.text || '').join(' ') || e.innerText")
                if unidade not in sem_acento(escolhida):
                    raise ErroRobo("login", "O apLIS pediu a unidade e o LAPP não está escolhido. Escolha na janela "
                                            "do robô e retome.")
                self._confirmar(m)
                log.info("Caixa \"Selecione a sua Unidade\" confirmada com %s.", self.cfg.get("unidade", "LAPP"))
                self.page.wait_for_timeout(500)
                continue
            if not re.search(r"nao esta em um status|aberta recentemente|atencao|aviso", txt):
                return
            self._confirmar(m)
            self.page.wait_for_timeout(500)

    def _campo(self, rotulo: str, escopo=None):
        lit = xpath_literal(rotulo)
        xp = (f"xpath=.//*[not(self::script) and not(self::style) and (normalize-space(text())={lit} or "
              f"starts-with(normalize-space(text()), {lit}))]/following::*[(self::input and not(@type='hidden') and "
              f"not(@type='radio') and not(@type='checkbox') and not(@type='button')) or self::select or "
              f"self::textarea or @contenteditable='true'][1]")
        loc = (escopo or self.page).locator(xp).first
        try:
            loc.wait_for(state="attached", timeout=self.espera)
        except Exception as e:  # noqa: BLE001
            raise ErroRobo("tela", f"Campo \"{rotulo}\" não encontrado na tela.") from e
        return loc

    def _valor(self, campo) -> str:
        try:
            return campo.input_value().strip()
        except Exception:  # noqa: BLE001
            return (campo.inner_text() or "").strip()

    def _confirmar(self, escopo=None) -> None:
        base = escopo or self._modal() or self.page
        cands = base.locator(self.sel["botao_confirmar_modal"])
        for i in range(cands.count() - 1, -1, -1):
            try:
                if cands.nth(i).is_visible():
                    cands.nth(i).click()
                    self._esperar()
                    return
            except ErroRobo:
                raise
            except Exception:  # noqa: BLE001
                continue
        raise ErroRobo("tela", "Botão de confirmar (V) não encontrado no modal.")

    def _icone(self, chave: str) -> None:
        loc = self.page.locator(self.sel[chave])
        for i in range(loc.count()):
            try:
                if loc.nth(i).is_visible():
                    loc.nth(i).click()
                    self._esperar()
                    return
            except ErroRobo:
                raise
            except Exception:  # noqa: BLE001
                continue
        raise ErroRobo("tela", f"Botão \"{chave}\" não encontrado (calibrar seletor no config.json).")

    def _auto(self, campo, texto: str, escolher: str | None = None) -> None:
        alvo = sem_acento(escolher or texto)
        campo.click()
        try:
            campo.fill("")
        except Exception:  # noqa: BLE001
            pass
        campo.type(texto, delay=60)
        # Mapeado em 18/12: a busca da topografia às vezes demora alguns segundos (spinner no campo).
        for _ in range(16):
            self.page.wait_for_timeout(700)
            opcoes = self.page.locator(SUGESTOES)
            textos: list[tuple[int, str]] = []
            for i in range(min(opcoes.count(), 50)):
                try:
                    textos.append((i, sem_acento(opcoes.nth(i).inner_text())))
                except Exception:  # noqa: BLE001
                    continue
            # Prefere a opção idêntica (ex.: "Positivo" antes de "Positivo forte"), depois começo, depois trecho.
            for teste in (lambda t: t == alvo, lambda t: t.startswith(alvo), lambda t: alvo in t):
                achou = next((i for i, t in textos if teste(t)), None)
                if achou is not None:
                    opcoes.nth(achou).click()
                    self.page.wait_for_timeout(400)
                    return
        raise ErroRobo("tela", f"Opção \"{escolher or texto}\" não apareceu na lista de sugestões.")

    def _select(self, campo, texto: str) -> None:
        if campo.evaluate("e => e.tagName.toLowerCase()") != "select":
            self._auto(campo, texto)
            return
        opcoes = campo.evaluate("e => Array.from(e.options).map(o => o.label || o.text)")
        alvo = next((o for o in opcoes if sem_acento(o) == sem_acento(texto)), None) or \
            next((o for o in opcoes if sem_acento(texto) in sem_acento(o)), None)
        if not alvo:
            raise ErroRobo("tela", f"Opção \"{texto}\" não existe na lista.")
        campo.select_option(label=alvo)

    def _abrir(self, area: str, codigo: str) -> None:
        if self._aberta == (area, codigo):
            return
        self._area(area)
        busca = self.page.locator(self.sel["busca_codigo"]).first
        busca.wait_for(state="visible", timeout=self.espera)
        busca.fill(codigo)
        busca.press("Enter")
        self._esperar()
        self.page.wait_for_timeout(800)
        self._fechar_avisos()
        # Mapeado em 18/12: na Técnica, a IHQ nova abre junto o modal "Fotos da Requisição", que cobre o
        # formulário. Fecha no X (não grava nada).
        for _ in range(3):
            m = self._modal()
            if not m or "fotos da requisicao" not in sem_acento(m.inner_text()[:200]):
                break
            self._fechar_modal(m)
        # Mapeado em 18/12: o número aberto fica em input#CodRequisicao. Pelo rótulo "Requisição" o robô
        # achava antes o campo de pesquisa do menu (#mPesquisa), que fica vazio.
        campo_req = self.page.locator(self.sel.get("campo_requisicao", "#CodRequisicao")).first
        if not campo_req.count():
            campo_req = self._campo("Requisição")
        if sem_acento(self._valor(campo_req)) != sem_acento(codigo):
            raise ErroRobo("nao_encontrado", f"A requisição {codigo} não abriu na tela de {area}.")
        self._aberta = (area, codigo)

    def _login(self) -> None:
        self.page.goto(self.cfg["base_url"])
        self._esperar()
        if "/areas/" in self.page.url:
            return
        # Aviso de LGPD da tela de login é um modal que bloqueia os campos: segue em "Prosseguir".
        aviso = self.page.locator(".ui-dialog:visible button:has-text('Prosseguir'), "
                                  ".ui-dialog:visible input[value='Prosseguir']")
        if aviso.count():
            aviso.first.click()
            self.page.wait_for_timeout(500)
        if os.environ.get("APLIS_LOGIN_MANUAL") == "1" and not self._headless:
            # A pessoa faz o login na janela do navegador do robô (como no protótipo).
            log.info("Aguardando o login manual no apLIS na janela do navegador (até 5 min)...")
            try:
                self.page.wait_for_url(re.compile(r".*/areas/.*"), timeout=300000)
            except Exception as e:  # noqa: BLE001
                raise ErroRobo("login", "O login manual no apLIS não foi feito a tempo.") from e
            self._esperar()
            return
        # Mapeado em 18/12: a senha é input#senha com type="text" (mascarado por CSS), usuário é input#login.
        senha = self.page.locator("input#senha:visible, input[type='password']:visible").first
        if not senha.count():
            raise ErroRobo("login", "Tela de login do apLIS não reconhecida.")
        usuario = self.page.locator("input#login:visible").first
        if not usuario.count():
            usuario = self.page.locator("xpath=(//input[(@type='text' or @type='email' or not(@type)) and not(@type='hidden')])[1]").first
        # Mapeado em 18/12: o campo de senha troca cada letra por "•" e guarda a senha real a cada TECLA.
        # Com fill() a senha escondida ficava vazia e o apLIS nem enviava. Por isso digita tecla por tecla.
        usuario.fill("")
        usuario.press_sequentially(self._usuario, delay=40)
        senha.click()
        senha.fill("")
        senha.press_sequentially(self._senha, delay=40)
        enviar = self.page.locator(self.sel.get("login_enviar", "button:has-text('Enviar'):visible, "
                                                "input[type='submit']:visible, input[value='Enviar']:visible"))
        if enviar.count():
            enviar.first.click()
        else:
            senha.press("Enter")
        try:
            self.page.wait_for_url(re.compile(r".*/areas/.*"), timeout=60000)
        except Exception as e:  # noqa: BLE001
            raise ErroRobo("login", "Login no apLIS não concluiu (usuário, senha ou bloqueio).") from e
        self._esperar()

    # ------------------------------------------------------------------ etapas

    def buscar_ihq_existente(self, original: str) -> str | None:
        """Procura IHQ já aberta para o caso pelos Exames Anteriores da Admissão (RF-06).

        Mapeado em 17/12: a IHQ não aparece na tela do caso nem no modal de Revisão Interna,
        só em Exames Anteriores (todos os exames do paciente). A decisão fica em regras.ihq_do_caso.
        """
        self._abrir("admissao", original)
        self._clicar_visivel(self.sel["exames_anteriores_admissao"], "Exames Anteriores")
        self.page.wait_for_timeout(1000)
        m = self._modal()
        if not m:
            raise ErroRobo("tela", "Modal \"Exames Anteriores\" não abriu.")
        linhas = []
        itens = m.locator(self.sel["exames_anteriores_linha"])
        for i in range(itens.count()):
            linha = ler_linha(itens.nth(i).inner_text())
            if linha:
                linhas.append(linha)
        self._fechar_modal(m)
        v = ihq_do_caso(original, linhas, self.cfg.get("digito_ihq", "7"))
        if v.duvida:
            raise ErroRobo("conferir", v.duvida)
        return v.ihq

    def criar_ihq(self, original: str) -> str:
        self._abrir("admissao", original)
        self._clicar_visivel(self.sel["menu_revisao_interna"], "Revisão Interna / Exame Complementar")
        self.page.wait_for_timeout(800)
        m = self._modal()
        if not m:
            raise ErroRobo("tela", "Modal \"Revisão Interna / Exame Complementar\" não abriu.")
        exame = m.locator(self.sel["revisao_campo_exame"]).first
        self._auto(exame, self.cfg["codigo_exame_ihq"], escolher=self.cfg["nome_exame_ihq"])
        if sem_acento(self.cfg["nome_exame_ihq"]) not in sem_acento(self._valor(exame)):
            raise ErroRobo("tela", f"O exame não ficou como {self.cfg['nome_exame_ihq']}.")
        m.locator(self.sel["revisao_confirmar"]).first.click()
        self._esperar()
        destino = ""
        for _ in range(30):
            campo = self.page.locator(self.sel["revisao_requisicao_destino"]).first
            try:
                destino = self._valor(campo) if campo.count() else ""
            except Exception:  # noqa: BLE001
                destino = ""
            if re.fullmatch(r"\d{3}-\d{4,6}", destino or ""):
                break
            self.page.wait_for_timeout(500)
        else:
            raise ErroRobo("conferir", "A IHQ pode ter sido criada, mas não consegui ler o número. Confira no apLIS "
                                       "antes de reprocessar.")
        m = self._modal()
        if m:
            self._fechar_modal(m)
        self._aberta = None
        return destino

    def mudar_status(self, ihq: str, para: str) -> None:
        self._abrir("tecnica", ihq)
        # Mapeado em 18/12: depois do Salvar da Técnica, o apLIS já abre sozinho a "Mudança de Status"
        # (com o próximo setor sugerido). Nesse caso usa o modal aberto em vez de clicar no ícone.
        m = self._modal()
        if not m or "mudanca de status" not in sem_acento(m.inner_text()[:200]):
            self._icone("botao_mudar_status")
        m = self._modal()
        if not m or "status" not in sem_acento(m.inner_text()):
            raise ErroRobo("tela", "Modal \"Mudança de Status\" não abriu.")
        self._select(self._campo("Para", escopo=m), para)
        self._confirmar(m)
        self.page.wait_for_timeout(800)
        self._fechar_avisos()

    def preencher_tecnica(self, ihq: str, original: str, supervisor: str, topografia: str) -> None:
        self._aberta = None  # recarrega a requisição para começar de um formulário limpo
        self._abrir("tecnica", ihq)
        if self.cfg.get("macroscopista"):
            self._select(self._campo("Macroscopista"), self.cfg["macroscopista"])
        self._select(self._campo("Patologista Supervisor"), supervisor)
        proc = self._campo("Procedimento")
        if sem_acento(self.cfg["procedimento"]) not in sem_acento(self._valor(proc)):
            self._auto(proc, self.cfg["procedimento"])
            self.page.wait_for_timeout(1200)
        self._auto(self._campo("1ª Topografia"), topografia.capitalize(), escolher=topografia)
        # Mapeado em 18/12: o parecer é um editor rico (div#divLaudo<id>.hasRichtext). O 1º campo depois do
        # rótulo é o seletor de FONTE do editor, então só cai no rótulo se o seletor não achar o editor.
        sel_parecer = self.sel.get("campo_parecer")
        parecer = self.page.locator(sel_parecer).first if sel_parecer else None
        if parecer is None or not parecer.count():
            parecer = self._campo("Parecer Macroscópico")
        atual = self._valor(parecer)
        texto = atual.replace("[x]", original) if "[x]" in atual else self.cfg["modelo_parecer"].format(original=original)
        parecer.click()
        self.page.keyboard.press("Control+A")
        self.page.keyboard.type(texto)

    # Mapeado em 18/12: as lâminas ficam numa <table> sem id/classe, uma linha por lâmina com as células
    # Bloco / Número / Coloração-Anticorpo (ex.: "MART-1 (Melan A)"). Há uma cópia escondida da tabela.
    _JS_LAMINAS = """() => {
        const vis = e => !!(e.offsetWidth || e.offsetHeight || e.getClientRects().length);
        const out = [];
        for (const t of document.querySelectorAll('table')) {
            if (!vis(t)) continue;
            for (const tr of t.querySelectorAll('tr')) {
                const tds = tr.querySelectorAll('td');
                if (tds.length >= 3) out.push(tds[2].innerText.trim());
            }
        }
        return out;
    }"""

    def laminas_existentes(self) -> set[str]:
        try:
            return {sem_acento(t) for t in self.page.evaluate(self._JS_LAMINAS) if t}
        except Exception:  # noqa: BLE001
            return set()

    def incluir_laminas(self, ihq: str, anticorpos: list[str]) -> None:
        # Não duplica: se a etapa rodar de novo (robô reiniciou), pula anticorpos que já têm lâmina.
        existentes = self.laminas_existentes()
        for ac in anticorpos:
            if sem_acento(ac) in existentes:
                log.info("Lâmina de %s já existe na %s; pulando.", ac, ihq)
                continue
            self.page.locator(self.sel["secao_laminas_mais"]).first.click()
            self.page.wait_for_timeout(600)
            m = self._modal()
            if not m or "lamina" not in sem_acento(m.inner_text()):
                raise ErroRobo("tela", "Modal \"Detalhes da Lâmina\" não abriu.")
            m.get_by_text("Anticorpo", exact=True).first.click()
            self.page.wait_for_timeout(300)
            # Mapeado em 18/12: o 1º input depois de "Anticorpo" é #lamColoracao, que fica ESCONDIDO quando
            # Anticorpo está marcado. O campo certo é o autocomplete visível do modal.
            caixa = m.locator("input.ui-autocomplete-input:visible").first
            if not caixa.count():
                caixa = m.locator("xpath=.//*[normalize-space(text())='Anticorpo']/following::input"
                                  "[not(@type='radio') and not(@type='hidden')]").locator("visible=true").first
            self._auto(caixa, ac)
            if sem_acento(ac) not in sem_acento(self._valor(caixa)):
                raise ErroRobo("dado_ausente", f"Anticorpo \"{ac}\" não encontrado no cadastro do apLIS.")
            self._confirmar(m)
            self.page.wait_for_timeout(500)

    def salvar_tecnica(self, ihq: str) -> None:
        self._icone("botao_salvar")
        self.page.wait_for_timeout(1000)
        self._fechar_avisos()

    def preencher_diagnostico(self, ihq: str, diagnostico: str, modelo: str, laudo_origem: str) -> bool:
        """Microscopia (mapeado em 18/12 na 726-5143, só leitura): Diagnóstico Microscópico = input#DesDiagnostico
        (autocomplete); Laudo Microscópico = div#divLaudoMicro (editor rico do apLIS, contenteditable, com modelos
        por "@"). Regra do João: linha em branco, modelo @IHQ-Geral e, abaixo, o laudo micro do caso de origem.
        Grava no ✓ da esquerda (#btnGravar, "Gravar diagnóstico"). Nunca toca em "Assina e libera" (#a_msal).
        Devolve False se já estava tudo preenchido (etapa refeita)."""
        self._abrir("microscopia", ihq)
        diag = self.page.locator(self.sel.get("diag_micro", "#DesDiagnostico")).first
        if not diag.is_visible():
            raise ErroRobo("tela", "O campo \"Diagnóstico Microscópico\" não apareceu (topografia não selecionada?).")
        laudo_div = self.page.locator(self.sel.get("laudo_micro", "#divLaudoMicro")).first
        trecho = sem_acento(" ".join(laudo_origem.split())[:40])
        num, busca = self._numero_e_texto(diagnostico)
        diag_ok = bool(self._valor(diag))  # IHQ nova vem vazia; preenchido = etapa refeita
        laudo_ok = bool(trecho) and trecho in sem_acento(" ".join((laudo_div.inner_text() or "").split()))
        if diag_ok and laudo_ok:
            return False
        if not diag_ok:
            item = self._escolher_numerado(diag, busca, num)
            valor = sem_acento(self._valor(diag))
            # O apLIS pode pôr no campo o código ("CEC") ou só a descrição ("Carcinoma de Células Escamosas").
            if not valor or valor not in item and not any(p in valor for p in item.split(" - ") if len(p) > 2):
                raise ErroRobo("tela", f"Escolhi \"{diagnostico}\" na lista, mas o campo ficou com \"{self._valor(diag)}\".")
            log.info("Diagnóstico Microscópico: campo ficou com %r", self._valor(diag))
        if not laudo_ok:
            antes = laudo_div.inner_text() or ""
            if antes.strip():
                raise ErroRobo("conferir", "O Laudo Microscópico já tem texto diferente do esperado; "
                                           "confira na tela antes de reprocessar.")
            laudo_div.click()
            self.page.keyboard.press("Control+End")
            self.page.keyboard.press("Enter")  # padrão do laboratório: começa com uma linha em branco
            self._modelo_laudo(laudo_div, modelo)
            self.page.keyboard.press("Control+End")
            self._trocar_colchetes(laudo_div, self.cfg.get("fim_modelo_laudo", ":"))
            # João (18/12): depois dos dois pontos, uma linha em branco antes do laudo de origem
            for _ in range(int(self.cfg.get("quebras_apos_modelo", 2))):
                self.page.keyboard.press("Enter")
            linhas = laudo_origem.split("\n")
            for i, linha in enumerate(linhas):
                if linha:
                    self.page.keyboard.insert_text(linha)
                if i < len(linhas) - 1:
                    self.page.keyboard.press("Enter")
            self.page.wait_for_timeout(400)
            depois = sem_acento(" ".join((laudo_div.inner_text() or "").split()))
            if trecho not in depois:
                raise ErroRobo("tela", "O laudo do caso de origem não ficou no Laudo Microscópico.")
        self._clicar_visivel(self.sel.get("gravar_diagnostico", "#btnGravar"), "Gravar diagnóstico")
        self.page.wait_for_timeout(800)
        self._fechar_avisos()
        return True

    @staticmethod
    def _numero_e_texto(valor: str) -> tuple[int | None, str]:
        """"2 - CEC" -> (2, "CEC"): o número é a posição na lista do apLIS, que repete o código com e sem descrição."""
        m = re.match(r"\s*(\d+)\s*-\s*(.+)", valor or "")
        return (int(m.group(1)), m.group(2).strip()) if m else (None, (valor or "").strip())

    def _escolher_numerado(self, campo, busca: str, numero: int | None) -> str:
        """Digita `busca` e escolhe a opção nº `numero` da lista (os itens vêm como "2CEC - Carcinoma...",
        número grudado no código; mapeado em 18/12 na 726-5143)."""
        alvo = sem_acento(busca)
        campo.click()
        try:
            campo.fill("")
        except Exception:  # noqa: BLE001
            pass
        campo.type(busca, delay=60)
        for _ in range(16):
            self.page.wait_for_timeout(700)
            opcoes = self.page.locator(SUGESTOES)
            itens: list[tuple[int, str]] = []
            for i in range(min(opcoes.count(), 50)):
                try:
                    itens.append((i, sem_acento(opcoes.nth(i).inner_text())))
                except Exception:  # noqa: BLE001
                    continue
            if not itens:
                continue
            escolhido = None
            for i, t in itens:
                m = re.match(r"(\d+)\s*-?\s*(.*)", t, re.S)
                if numero is None:
                    if t.startswith(alvo):
                        escolhido = i
                        break
                elif m and int(m.group(1)) == numero and m.group(2).startswith(alvo):
                    escolhido = i
                    break
            if escolhido is None and numero is not None and len(itens) >= numero and alvo in itens[numero - 1][1]:
                escolhido = itens[numero - 1][0]  # lista sem número no texto: vale a posição
            if escolhido is not None:
                texto = dict(itens)[escolhido]
                opcoes.nth(escolhido).click()
                self.page.wait_for_timeout(600)
                return re.sub(r"^\d+\s*", "", texto.split("\n")[0]).strip()
        raise ErroRobo("dado_ausente", f"A opção {numero or ''} \"{busca}\" não apareceu na lista do apLIS.")

    def _trocar_colchetes(self, laudo_div, fim: str) -> None:
        """O @IHQ-Geral termina em "diagnóstico de []"; o João quer "diagnóstico de:" (o laudo vem abaixo)."""
        texto = laudo_div.inner_text() or ""
        limpo = texto.rstrip()
        if not limpo.endswith("[]"):
            return
        apagar = len(texto) - len(limpo) + 2
        if limpo[:-2].endswith(" "):
            apagar += 1
        for _ in range(apagar):
            self.page.keyboard.press("Backspace")
        self.page.keyboard.insert_text(fim)
        self.page.wait_for_timeout(200)
        if not (laudo_div.inner_text() or "").rstrip().endswith(fim) or "[]" in (laudo_div.inner_text() or ""):
            raise ErroRobo("tela", "Não consegui trocar o \"[]\" do modelo no Laudo Microscópico.")

    def _modelo_laudo(self, laudo_div, modelo: str) -> None:
        """Digita "@" no editor e escolhe o modelo (ex.: @IHQ-Geral) na lista que abre."""
        alvo = sem_acento(modelo.lstrip("@"))
        antes = len(laudo_div.inner_text() or "")
        self.page.keyboard.type("@" + modelo.lstrip("@")[:3], delay=80)
        for _ in range(12):
            self.page.wait_for_timeout(500)
            opcoes = self.page.locator(SUGESTOES)
            for i in range(min(opcoes.count(), 50)):
                try:
                    texto = sem_acento(opcoes.nth(i).inner_text())
                except Exception:  # noqa: BLE001
                    continue
                if alvo in texto:
                    opcoes.nth(i).click()
                    self.page.wait_for_timeout(600)
                    if len(laudo_div.inner_text() or "") <= antes + len(modelo):
                        raise ErroRobo("tela", f"O modelo {modelo} não foi inserido no Laudo Microscópico.")
                    return
        raise ErroRobo("dado_ausente", f"O modelo {modelo} não apareceu na lista do \"@\" no Laudo Microscópico.")

    def marcar_interpretacao(self, ihq: str, primeira: str, demais: str) -> int:
        """Microscopia > "Diagnóstico de Imunoistoquímica" (#divBtnImuno): na janela "Diagnóstico Anticorpo",
        a 1ª linha recebe `primeira` (ex.: Negativo) e as demais `demais` (ex.: Positivo); grava no ✓ (#ihq_sal).
        Mapeado em 18/12 na 726-5143. Nunca toca em "Assina e libera a requisição" (#a_msal)."""
        self._abrir("microscopia", ihq)
        self._icone("botao_imuno_micro")
        self.page.wait_for_timeout(600)
        m = self._modal()
        if not m or "anticorpo" not in sem_acento(m.inner_text()[:200]):
            raise ErroRobo("tela", "Janela \"Diagnóstico Anticorpo\" não abriu.")
        linhas = self.page.locator(self.sel.get("imuno_linhas", "#divImuno tr[idlamina]"))
        n = linhas.count()
        if n == 0:
            self._fechar_modal(m)
            raise ErroRobo("dado_ausente", f"A {ihq} não tem lâminas na janela de Diagnóstico Anticorpo.")
        mudou = False
        for i in range(n):
            alvo = primeira if i == 0 else demais
            campo = linhas.nth(i).locator(self.sel.get("imuno_interpretacao", "input.int")).first
            if sem_acento(self._valor(campo)) == sem_acento(alvo):
                continue  # já marcado (etapa refeita)
            self._auto(campo, alvo)
            if sem_acento(alvo) not in sem_acento(self._valor(campo)):
                self._fechar_modal(m)
                raise ErroRobo("dado_ausente", f"A opção \"{alvo}\" não existe na Interpretação do apLIS.")
            mudou = True
        if not mudou:
            self._fechar_modal(m)
            return n
        self.page.locator(self.sel.get("imuno_salvar", "#ihq_sal")).first.click()
        self._esperar()
        self.page.wait_for_timeout(800)
        self._fechar_avisos()
        return n
