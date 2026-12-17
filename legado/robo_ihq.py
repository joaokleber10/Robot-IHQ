#!/usr/bin/env python3
"""
Robô IHQ - leva um caso de imuno-histoquímica da Admissão até a Microscopia no apLIS.

Fluxo (igual ao vídeo do passo a passo):
  1. Admissão: abre a requisição original > Revisão Interna / Exame Complementar >
     exame 6 (Imunoistoquímica Interna) > confirma. Nasce a requisição 726-xxxx.
  2. Técnica: abre a 726-xxxx, muda o status para Imunopatologia, preenche patologista
     supervisor, procedimento, topografia (do laudo de origem), parecer macroscópico,
     cria uma lâmina por anticorpo, salva e muda o status para Microscopia.

Uso:
  python robo_ihq.py --pdf lista_do_dia.pdf          (lê os números dos casos no PDF)
  python robo_ihq.py --original 126-10001
  python robo_ihq.py --original 126-10001 --anticorpos "P63,S100,CK7"   (troca o painel padrão)
  python robo_ihq.py --lote casos.csv
  python robo_ihq.py --mapear 126-10001 --ihq 726-4001   (só lê as telas e gera mapa_telas.json, não grava nada)

Opções úteis:
  --passo-a-passo   pausa antes de cada ação que grava algo no apLIS
  --topografia X    força a topografia (senão lê do laudo de origem)
  --supervisor X    força o patologista supervisor (senão usa o patologista responsável da origem)
"""
import argparse
import base64
import csv
import datetime as dt
import json
import logging
import os
import pathlib
import re
import sys
import time
import unicodedata
import urllib.request
from urllib.parse import parse_qs, urlparse

try:
    from playwright.sync_api import TimeoutError as PWTimeout
    from playwright.sync_api import sync_playwright
except ImportError:  # pragma: no cover
    print("Falta instalar o Playwright. Rode: pip install -r requirements.txt && playwright install chromium")
    sys.exit(1)

AQUI = pathlib.Path(__file__).resolve().parent
LOG = logging.getLogger("robo_ihq")


# ----------------------------------------------------------------------------- utilidades

def carregar_env(caminho):
    """Lê um arquivo .env simples (CHAVE=valor) sem depender de bibliotecas."""
    if not caminho.exists():
        return
    for linha in caminho.read_text(encoding="utf-8").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        k, v = linha.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def sem_acento(s):
    return "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").lower().strip()


def xpath_literal(s):
    if "'" not in s:
        return f"'{s}'"
    if '"' not in s:
        return f'"{s}"'
    partes = s.split("'")
    return "concat(" + ", \"'\", ".join(f"'{p}'" for p in partes) + ")"


class ErroRobo(Exception):
    pass


# ----------------------------------------------------------------------------- robô

class Robo:
    def __init__(self, page, cfg, passo_a_passo=False):
        self.page = page
        self.cfg = cfg
        self.sel = cfg["seletores"]
        self.passo = passo_a_passo
        self.espera = cfg.get("tempo_espera_ms", 15000)

    # ---------- básicos

    def pausa(self, acao):
        LOG.info("PRÓXIMA AÇÃO: %s", acao)
        if self.passo:
            r = input(f"\n>>> {acao}\n    Enter para continuar, 'p' para pular este caso: ").strip().lower()
            if r == "p":
                raise ErroRobo("caso pulado pelo operador")

    def esperar_rede(self):
        try:
            self.page.wait_for_load_state("networkidle", timeout=self.espera)
        except PWTimeout:
            pass
        # telas do apLIS mostram "Aguarde..." durante carregamentos
        try:
            self.page.get_by_text("Aguarde", exact=False).first.wait_for(state="hidden", timeout=self.espera)
        except PWTimeout:
            pass

    def au(self):
        q = parse_qs(urlparse(self.page.url).query)
        return q.get("au", [""])[0]

    def ir_para_area(self, area):
        url = f"{self.cfg['base_url']}/areas/{area}/inicio.php"
        if self.au():
            url += f"?au={self.au()}"
        LOG.info("Abrindo tela %s", area)
        self.page.goto(url)
        self.esperar_rede()

    def modal(self):
        """Último modal/diálogo visível na tela (ou None)."""
        loc = self.page.locator(self.sel["modal_visivel"])
        n = loc.count()
        for i in range(n - 1, -1, -1):
            m = loc.nth(i)
            try:
                if m.is_visible():
                    return m
            except Exception:
                continue
        return None

    def fechar_avisos(self):
        """Fecha avisos informativos ("Esta requisição não está em um status de técnica...",
        "aberta recentemente por outro colaborador"). Devolve o texto do aviso fechado."""
        textos = []
        for _ in range(3):
            m = self.modal()
            if not m:
                break
            txt = (m.inner_text() or "").strip()
            if not re.search(r"n[aã]o est[aá] em um status|aberta recentemente|aten[cç][aã]o|aviso", sem_acento(txt)):
                break
            LOG.info("Aviso do sistema: %s", " ".join(txt.split())[:200])
            textos.append(txt)
            self.clicar_confirmar(m)
            self.page.wait_for_timeout(500)
        return textos

    def campo(self, rotulo, escopo=None):
        """Primeiro campo de formulário depois do texto de rótulo (ex.: 'Patologista Supervisor')."""
        base = escopo if escopo is not None else self.page
        lit = xpath_literal(rotulo)
        xp = (
            f"xpath=.//*[not(self::script) and not(self::style) and "
            f"(normalize-space(text())={lit} or starts-with(normalize-space(text()), {lit}))]"
            f"/following::*[(self::input and not(@type='hidden') and not(@type='radio') and not(@type='checkbox') and not(@type='button'))"
            f" or self::select or self::textarea or @contenteditable='true'][1]"
        )
        loc = base.locator(xp).first
        loc.wait_for(state="attached", timeout=self.espera)
        return loc

    def clicar_confirmar(self, escopo=None):
        base = escopo if escopo is not None else (self.modal() or self.page)
        cands = base.locator(self.sel["botao_confirmar_modal"])
        for i in range(cands.count() - 1, -1, -1):
            c = cands.nth(i)
            try:
                if c.is_visible():
                    c.click()
                    self.esperar_rede()
                    return
            except Exception:
                continue
        raise ErroRobo("não achei o botão de confirmar (V) no modal; ajuste 'botao_confirmar_modal' no config.json")

    def clicar_icone(self, chave):
        loc = self.page.locator(self.sel[chave])
        for i in range(loc.count()):
            c = loc.nth(i)
            try:
                if c.is_visible():
                    c.click()
                    self.esperar_rede()
                    return
            except Exception:
                continue
        raise ErroRobo(f"não achei o botão '{chave}'; ajuste esse seletor no config.json")

    def preencher_auto(self, campo, texto, escolher=None):
        """Preenche um campo com lista de sugestões (autocomplete) e escolhe a opção."""
        alvo = escolher or texto
        campo.click()
        try:
            campo.fill("")
        except Exception:
            pass
        campo.type(texto, delay=60)
        self.page.wait_for_timeout(900)
        alvo_n = sem_acento(alvo)
        opcoes = self.page.locator("li:visible, .dropdown-item:visible, .ui-menu-item:visible, [role='option']:visible, .autocomplete-suggestion:visible, .tt-suggestion:visible")
        for i in range(min(opcoes.count(), 50)):
            o = opcoes.nth(i)
            try:
                t = sem_acento(o.inner_text())
            except Exception:
                continue
            if t == alvo_n or t.startswith(alvo_n) or alvo_n in t:
                o.click()
                self.page.wait_for_timeout(400)
                return
        # sem lista reconhecida: tenta primeira sugestão por teclado
        campo.press("ArrowDown")
        campo.press("Enter")
        self.page.wait_for_timeout(400)

    def escolher_select(self, campo, texto):
        tag = campo.evaluate("e => e.tagName.toLowerCase()")
        if tag == "select":
            opcoes = campo.evaluate("e => Array.from(e.options).map(o => o.label || o.text)")
            alvo = next((o for o in opcoes if sem_acento(o) == sem_acento(texto)), None) or \
                next((o for o in opcoes if sem_acento(texto) in sem_acento(o)), None)
            if not alvo:
                raise ErroRobo(f"opção '{texto}' não existe na lista ({', '.join(opcoes[:15])}...)")
            campo.select_option(label=alvo)
        else:
            self.preencher_auto(campo, texto)

    def valor(self, campo):
        try:
            return campo.input_value().strip()
        except Exception:
            return (campo.inner_text() or "").strip()

    def abrir_codigo(self, codigo):
        busca = self.page.locator(self.sel["busca_codigo"]).first
        busca.wait_for(state="visible", timeout=self.espera)
        busca.click()
        busca.fill(codigo)
        busca.press("Enter")
        self.esperar_rede()
        self.page.wait_for_timeout(800)

    # ---------- login

    def login(self, usuario, senha):
        LOG.info("Abrindo %s", self.cfg["base_url"])
        self.page.goto(self.cfg["base_url"])
        self.esperar_rede()
        if "/areas/" in self.page.url:
            LOG.info("Sessão já aberta")
            return
        senha_loc = self.page.locator("input[type='password']:visible").first
        if usuario and senha and senha_loc.count():
            user_loc = self.page.locator(
                "xpath=(//input[(@type='text' or @type='email' or not(@type)) and not(@type='hidden')])[1]").first
            user_loc.fill(usuario)
            senha_loc.fill(senha)
            senha_loc.press("Enter")
        LOG.info("Aguardando o login (se precisar, faça o login na janela do navegador)...")
        self.page.wait_for_url(re.compile(r".*/areas/.*"), timeout=180000)
        self.esperar_rede()
        LOG.info("Login ok")

    # ---------- topografia do laudo de origem

    def topografias_api(self, original, usuario, senha):
        """Tenta ler as topografias do laudo de origem pela API (requisicaoResultado)."""
        cod = re.sub(r"\D", "", original)
        corpo = json.dumps({"ver": 1, "cmd": "requisicaoResultado", "dat": {"codRequisicao": int(cod)}}).encode()
        req = urllib.request.Request(f"{self.cfg['base_url']}/api/integracao.php", data=corpo,
                                     headers={"Content-Type": "application/json"})
        token = base64.b64encode(f"{usuario}:{senha}".encode()).decode()
        req.add_header("Authorization", f"Basic {token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                dados = json.loads(r.read().decode("utf-8"))
        except Exception as e:
            LOG.info("API indisponível para topografia (%s); vou ler pela tela", e)
            return []
        dat = dados.get("dat", {})
        if not dat.get("sucesso"):
            LOG.info("API recusou (%s); vou ler pela tela", dat.get("msgErro"))
            return []
        tops = []
        for p in dat.get("procedimentos") or []:
            for t in p.get("topografias") or []:
                if t.get("nome") and t["nome"] not in tops:
                    tops.append(t["nome"])
        return tops

    def topografias_tela(self, original):
        """Lê as topografias do laudo de origem pelo modal 'Exames Anteriores' da Técnica."""
        self.clicar_icone("botao_exames_anteriores")
        m = self.modal()
        if not m:
            raise ErroRobo("modal de Exames Anteriores não abriu")
        item = m.get_by_text(original, exact=True).first
        item.click()
        self.page.wait_for_timeout(1200)
        txt = m.inner_text()
        tops = re.findall(r"Topografia\s*\n\s*\d+\s*-\s*([^\n]+)", txt)
        fechar = m.locator("[class*='close' i], [title*='echar' i], .fa-times, .fa-xmark").first
        try:
            fechar.click()
        except Exception:
            self.page.keyboard.press("Escape")
        self.page.wait_for_timeout(400)
        return [t.strip() for t in tops]

    # ---------- passo 1: admissão

    def admissao_criar_ihq(self, original):
        self.ir_para_area("admissao")
        LOG.info("Abrindo requisição original %s", original)
        self.abrir_codigo(original)
        req = self.valor(self.campo("Requisição"))
        if sem_acento(req) != sem_acento(original):
            raise ErroRobo(f"requisição original não abriu (tela mostra '{req}')")
        supervisor = ""
        try:
            supervisor = self.valor(self.campo("Patologista Responsável"))
        except Exception:
            pass

        self.page.locator(self.sel["menu_revisao_interna"]).first.click()
        self.page.wait_for_timeout(800)
        m = self.modal()
        if not m:
            raise ErroRobo("modal 'Revisão Interna / Exame Complementar' não abriu")
        exame = self.campo("Exame", escopo=m)
        self.preencher_auto(exame, self.cfg["codigo_exame_ihq"], escolher=self.cfg["nome_exame_ihq"])
        if sem_acento(self.cfg["nome_exame_ihq"]) not in sem_acento(self.valor(exame)):
            raise ErroRobo(f"exame não ficou como {self.cfg['nome_exame_ihq']} (ficou '{self.valor(exame)}')")
        self.pausa(f"Criar requisição de IHQ a partir de {original}")
        self.clicar_confirmar(m)

        destino = ""
        for _ in range(30):
            m = self.modal()
            if m:
                try:
                    destino = self.valor(self.campo("Requisição Destino", escopo=m))
                except Exception:
                    destino = ""
            if re.fullmatch(r"\d+-\d+", destino or ""):
                break
            self.page.wait_for_timeout(500)
        if not re.fullmatch(r"\d+-\d+", destino or ""):
            raise ErroRobo("não consegui ler o número da nova requisição de IHQ")
        LOG.info("Requisição de IHQ criada: %s (supervisor na origem: %s)", destino, supervisor or "?")
        try:
            m.locator("[class*='close' i], [title*='echar' i], .fa-times, .fa-xmark").first.click()
        except Exception:
            self.page.keyboard.press("Escape")
        return destino, supervisor

    # ---------- passo 2: técnica

    def mudar_status(self, para):
        self.clicar_icone("botao_mudar_status")
        m = self.modal()
        if not m or "status" not in sem_acento(m.inner_text()):
            raise ErroRobo("modal 'Mudança de Status' não abriu; ajuste 'botao_mudar_status' no config.json")
        self.escolher_select(self.campo("Para", escopo=m), para)
        self.pausa(f"Mudar status para {para}")
        self.clicar_confirmar(m)
        self.page.wait_for_timeout(800)
        self.fechar_avisos()

    def tecnica(self, codigo, original, anticorpos, supervisor, topografia):
        self.ir_para_area("tecnica")
        LOG.info("Abrindo %s na Técnica", codigo)
        self.abrir_codigo(codigo)
        self.fechar_avisos()

        self.mudar_status(self.cfg["status_tecnica"])

        if self.cfg.get("macroscopista"):
            self.escolher_select(self.campo("Macroscopista"), self.cfg["macroscopista"])
        if supervisor:
            self.escolher_select(self.campo("Patologista Supervisor"), supervisor)

        proc = self.campo("Procedimento")
        if sem_acento(self.cfg["procedimento"]) not in sem_acento(self.valor(proc)):
            self.preencher_auto(proc, self.cfg["procedimento"])
            self.page.wait_for_timeout(1200)

        if not topografia:
            tops = self.topografias_tela(original)
            if not tops:
                raise ErroRobo("não achei topografia no laudo de origem; use --topografia")
            if len(tops) > 1:
                LOG.warning("Laudo de origem tem %d topografias (%s); usando a primeira. Use --topografia para escolher.",
                            len(tops), "; ".join(tops))
            topografia = tops[0]
        LOG.info("Topografia: %s", topografia)
        top = self.campo("1ª Topografia")
        self.preencher_auto(top, topografia.capitalize(), escolher=topografia)

        parecer = self.campo("Parecer Macroscópico")
        atual = self.valor(parecer)
        texto = atual.replace("[x]", original) if "[x]" in atual else \
            self.cfg["modelo_parecer"].format(original=original)
        parecer.click()
        self.page.keyboard.press("Control+A")
        self.page.keyboard.type(texto)

        for ac in anticorpos:
            LOG.info("Incluindo lâmina: %s", ac)
            self.page.locator(self.sel["secao_laminas_mais"]).first.click()
            self.page.wait_for_timeout(600)
            m = self.modal()
            if not m or "lamina" not in sem_acento(m.inner_text()):
                raise ErroRobo("modal 'Detalhes da Lâmina' não abriu; ajuste 'secao_laminas_mais'")
            m.get_by_text("Anticorpo", exact=True).first.click()
            caixa = m.locator("xpath=.//*[normalize-space(text())='Anticorpo']/following::input[not(@type='radio') and not(@type='hidden')][1]").first
            self.preencher_auto(caixa, ac)
            if sem_acento(ac) not in sem_acento(self.valor(caixa)):
                raise ErroRobo(f"anticorpo '{ac}' não foi encontrado no cadastro (ficou '{self.valor(caixa)}')")
            self.clicar_confirmar(m)
            self.page.wait_for_timeout(500)

        self.pausa(f"Salvar a Técnica de {codigo} com {len(anticorpos)} lâminas")
        self.clicar_icone("botao_salvar")
        self.page.wait_for_timeout(1000)
        self.fechar_avisos()

        self.mudar_status(self.cfg["status_final"])
        LOG.info("%s enviado para %s", codigo, self.cfg["status_final"])

    # ---------- caso completo

    def processar(self, original, anticorpos, usuario, senha, topografia=None, supervisor=None):
        topo = topografia
        if not topo:
            tops = self.topografias_api(original, usuario, senha)
            if len(tops) > 1:
                LOG.warning("Laudo de origem tem %d topografias (%s); usando a primeira.", len(tops), "; ".join(tops))
            topo = tops[0] if tops else None
        codigo, sup_origem = self.admissao_criar_ihq(original)
        self.tecnica(codigo, original, anticorpos, supervisor or sup_origem, topo)
        return codigo

    # ---------- mapeamento (só leitura)

    def mapear(self, original, ihq=None):
        """Percorre as telas sem gravar nada e salva a estrutura dos campos/botões."""
        script = """
        () => {
          const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
          const nomeProprio = t => /^[A-ZÀ-Ú]{2,}( [A-ZÀ-Ú]{1,}){2,}$/.test(t);  // mascara nomes em maiúsculas
          const out = [];
          document.querySelectorAll('input,select,textarea,button,a,i,span,label,[contenteditable],[title],[onclick]').forEach(e => {
            if (!vis(e)) return;
            let t = (e.childElementCount === 0 ? (e.innerText || '') : '').trim().slice(0, 60);
            if (nomeProprio(t)) t = '<nome ocultado>';
            out.push({tag: e.tagName.toLowerCase(), id: e.id || undefined, name: e.getAttribute('name') || undefined,
              type: e.getAttribute('type') || undefined, cls: (e.className && e.className.baseVal === undefined ? e.className : '').slice(0, 80) || undefined,
              title: e.getAttribute('title') || undefined, placeholder: e.getAttribute('placeholder') || undefined,
              onclick: (e.getAttribute('onclick') || '').slice(0, 80) || undefined,
              editable: e.getAttribute('contenteditable') || undefined, texto: t || undefined});
          });
          return out;
        }"""
        mapa = {}
        self.ir_para_area("admissao")
        self.abrir_codigo(original)
        mapa["admissao"] = self.page.evaluate(script)
        try:
            self.page.locator(self.sel["menu_revisao_interna"]).first.click()
            self.page.wait_for_timeout(1200)
            mapa["admissao_modal_revisao"] = self.page.evaluate(script)
            self.page.keyboard.press("Escape")
        except Exception as e:
            mapa["admissao_modal_revisao_erro"] = str(e)
        self.ir_para_area("tecnica")
        if ihq:
            self.abrir_codigo(ihq)
            self.fechar_avisos()
        mapa["tecnica"] = self.page.evaluate(script)
        if ihq:
            for chave in ("botao_mudar_status", "botao_exames_anteriores"):
                try:
                    self.clicar_icone(chave)
                    self.page.wait_for_timeout(1000)
                    mapa[f"tecnica_{chave}"] = self.page.evaluate(script)
                except Exception as e:
                    mapa[f"tecnica_{chave}_erro"] = str(e)
                self.page.keyboard.press("Escape")
                self.page.wait_for_timeout(500)
        self.ir_para_area("microscopia")
        if ihq:
            self.abrir_codigo(ihq)
            self.fechar_avisos()
        mapa["microscopia"] = self.page.evaluate(script)
        destino = AQUI / "mapa_telas.json"
        destino.write_text(json.dumps(mapa, ensure_ascii=False, indent=1), encoding="utf-8")
        LOG.info("Mapa salvo em %s (sem valores de campos; nomes em maiúsculas ocultados)", destino)


# ----------------------------------------------------------------------------- entrada

def ler_lote(caminho):
    casos = []
    with open(caminho, encoding="utf-8-sig", newline="") as f:
        amostra = f.read(2048)
        f.seek(0)
        sep = ";" if amostra.count(";") >= amostra.count(",") else ","
        for linha in csv.DictReader(f, delimiter=sep):
            linha = {sem_acento(k): (v or "").strip() for k, v in linha.items() if k}
            if not linha.get("original"):
                continue
            acs = [a.strip() for a in re.split(r"[|/+]", linha.get("anticorpos", "")) if a.strip()]
            casos.append({"original": linha["original"], "anticorpos": acs,
                          "topografia": linha.get("topografia") or None,
                          "supervisor": linha.get("supervisor") or None})
    return casos


def ler_pdf(caminho):
    """Lê os números das requisições de origem (ex. 126-10001) em um PDF, na ordem em que aparecem."""
    try:
        from pypdf import PdfReader
    except ImportError:
        raise SystemExit("Falta instalar o pypdf. Rode: pip install -r requirements.txt")
    texto = "\n".join((pg.extract_text() or "") for pg in PdfReader(caminho).pages)
    vistos, numeros = set(), []
    for m in re.finditer(r"(?<![\d-])(\d{3})\s*-\s*(\d{1,6})(?![\d-])", texto):
        cod = f"{m.group(1)}-{m.group(2)}"
        if cod not in vistos:
            vistos.add(cod)
            numeros.append(cod)
    if not numeros:
        raise SystemExit(f"Nenhum número de requisição (formato 126-10001) encontrado em {caminho}. "
                         "Se o PDF for uma imagem escaneada, ele precisa de OCR antes.")
    return numeros


def ja_feitos(caminho):
    if not caminho.exists():
        return set()
    with open(caminho, encoding="utf-8", newline="") as f:
        return {r["original"] for r in csv.DictReader(f, delimiter=";") if r.get("status") == "ok"}


def registrar(caminho, linha):
    novo = not caminho.exists()
    with open(caminho, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["data_hora", "original", "ihq", "anticorpos", "status", "detalhe"], delimiter=";")
        if novo:
            w.writeheader()
        w.writerow(linha)


def main():
    ap = argparse.ArgumentParser(description="Robô IHQ apLIS: Admissão até Microscopia")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--pdf", help="PDF com os números das requisições de origem")
    g.add_argument("--original", help="requisição de origem, ex. 126-10001")
    g.add_argument("--lote", help="CSV com colunas original;anticorpos[;topografia;supervisor]")
    g.add_argument("--mapear", metavar="ORIGINAL", help="só lê as telas e gera mapa_telas.json")
    ap.add_argument("--anticorpos", help="troca o painel padrão do config.json; lista separada por vírgula")
    ap.add_argument("--ihq", help="com --mapear: uma requisição de IHQ já existente, para mapear Técnica e Microscopia")
    ap.add_argument("--topografia")
    ap.add_argument("--supervisor")
    ap.add_argument("--passo-a-passo", action="store_true")
    ap.add_argument("--invisivel", action="store_true", help="roda sem abrir a janela do navegador")
    ap.add_argument("--config", default=str(AQUI / "config.json"))
    a = ap.parse_args()

    carregar_env(AQUI / ".env")
    cfg = json.loads(pathlib.Path(a.config).read_text(encoding="utf-8"))
    usuario, senha = os.environ.get("APLIS_USUARIO", ""), os.environ.get("APLIS_SENHA", "")

    (AQUI / "logs").mkdir(exist_ok=True)
    arq_log = AQUI / "logs" / f"robo_{dt.datetime.now():%Y%m%d_%H%M%S}.log"
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(arq_log, encoding="utf-8"), logging.StreamHandler()])

    painel = [x.strip() for x in a.anticorpos.split(",") if x.strip()] if a.anticorpos else cfg.get("painel_anticorpos", [])
    if a.original:
        casos = [{"original": a.original, "anticorpos": painel, "topografia": a.topografia, "supervisor": a.supervisor}]
    elif a.pdf:
        numeros = ler_pdf(a.pdf)
        LOG.info("PDF %s: %d casos encontrados (%s)", a.pdf, len(numeros), ", ".join(numeros))
        casos = [{"original": n, "anticorpos": painel, "topografia": None, "supervisor": None} for n in numeros]
    elif a.lote:
        casos = ler_lote(a.lote)
        for c in casos:
            c["anticorpos"] = c["anticorpos"] or painel
    else:
        casos = []

    resultado = AQUI / "resultado.csv"
    feitos = ja_feitos(resultado)

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(str(AQUI / ".perfil_navegador"), headless=a.invisivel,
                                                   viewport={"width": 1600, "height": 900})
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on("dialog", lambda d: (LOG.info("Diálogo do navegador: %s", d.message), d.accept()))
        robo = Robo(page, cfg, passo_a_passo=a.passo_a_passo)
        robo.login(usuario, senha)

        if a.mapear:
            robo.mapear(a.mapear, a.ihq)
            ctx.close()
            return

        ok = falhas = 0
        for c in casos:
            if c["original"] in feitos:
                LOG.info("Pulando %s: já processado (veja resultado.csv)", c["original"])
                continue
            if not c["anticorpos"]:
                LOG.error("%s sem anticorpos; pulando", c["original"])
                continue
            LOG.info("===== Caso %s | anticorpos: %s", c["original"], ", ".join(c["anticorpos"]))
            linha = {"data_hora": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}", "original": c["original"], "ihq": "",
                     "anticorpos": "|".join(c["anticorpos"]), "status": "", "detalhe": ""}
            try:
                linha["ihq"] = robo.processar(c["original"], c["anticorpos"], usuario, senha,
                                              c.get("topografia"), c.get("supervisor"))
                linha["status"] = "ok"
                ok += 1
            except Exception as e:
                linha["status"] = "erro"
                linha["detalhe"] = str(e)[:300]
                falhas += 1
                LOG.exception("Falha no caso %s", c["original"])
                nome_arq = re.sub(r"\W", "_", c["original"])
                foto = AQUI / "logs" / f"erro_{nome_arq}_{dt.datetime.now():%H%M%S}.png"
                try:
                    page.screenshot(path=str(foto))
                    LOG.info("Print da tela no erro: %s", foto)
                except Exception:
                    pass
            registrar(resultado, linha)
        LOG.info("Fim: %d ok, %d com erro. Log: %s", ok, falhas, arq_log)
        ctx.close()


if __name__ == "__main__":
    main()
