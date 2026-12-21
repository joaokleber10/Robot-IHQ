import re
import json

import pytest
from sqlmodel import Session, select

from app import servicos as sv
from app.config import get_settings
from app.db import get_engine
from app.etapas import ADMISSAO, ETAPAS, SALVAR
from app.models import Caso, Execucao, StatusCaso, StatusExecucao, TipoComando
from robo.executor import Simulador
from robo.worker import Worker


class Espiao(Simulador):
    """Simulador que registra cada chamada ao 'apLIS'."""

    def __init__(self):
        super().__init__(espera_s=0)
        self.chamadas = []

    def __getattribute__(self, nome):
        attr = object.__getattribute__(self, nome)
        if callable(attr) and not nome.startswith("_") and nome != "capturar":
            def f(*a, **k):
                object.__getattribute__(self, "chamadas").append(nome)
                return attr(*a, **k)
            return f
        return attr


def nova_execucao(*originais, modo="simulacao"):
    with Session(get_engine()) as s:
        ex = sv.criar_execucao(s, "admin", None, [(o, None) for o in originais], ["P63", "CK7"], modo)
        ex.status = StatusExecucao.na_fila
        s.add(ex)
        s.commit()
        return ex.id


def casos(ex_id):
    with Session(get_engine()) as s:
        return {c.original: c for c in s.exec(select(Caso).where(Caso.execucao_id == ex_id))}


def confirmar_tudo(w, ex_id, limite=200, recusar_etapa=None):
    for _ in range(limite):
        w.ciclo()
        with Session(get_engine()) as s:
            ex = s.get(Execucao, ex_id)
            if ex.status not in sv.ATIVAS:
                return
            for c in sv.casos_da_execucao(s, ex_id):
                if c.status == StatusCaso.aguardando_confirmacao:
                    tipo = TipoComando.recusar if c.aguardando_etapa == recusar_etapa else TipoComando.confirmar
                    sv.emitir(s, tipo, ex_id, "joao", caso_id=c.id, etapa=c.aguardando_etapa)
    raise AssertionError("execução não terminou")


@pytest.fixture
def espiao():
    return Espiao()


def worker(espiao, confirmar=True):
    return Worker(get_settings(), lambda cfg: espiao, forcar_confirmacao=confirmar)


def test_nada_e_gravado_sem_confirmacao(espiao):
    ex_id = nova_execucao("126-10001")
    w = worker(espiao)
    for _ in range(20):
        w.ciclo()
    c = casos(ex_id)["126-10001"]
    assert c.status == StatusCaso.aguardando_confirmacao and c.aguardando_etapa == ADMISSAO
    assert "criar_ihq" not in espiao.chamadas


def test_fluxo_completo_com_confirmacoes(espiao):
    ex_id = nova_execucao("126-10001", "126-10002")
    confirmar_tudo(worker(espiao), ex_id)
    cs = casos(ex_id)
    assert all(c.status == StatusCaso.ok for c in cs.values())
    assert all(re.match(r"^7\d{2}-\d+$", c.ihq_criada) for c in cs.values())
    assert cs["126-10001"].topografia == "Pele"
    assert espiao.chamadas.count("criar_ihq") == 2
    with Session(get_engine()) as s:
        assert s.get(Execucao, ex_id).status == StatusExecucao.concluida
    log = (get_settings().logs_dir / f"execucao-{ex_id}.jsonl").read_text()
    assert '"evento": "fim"' in log


def test_caso_que_ja_tem_ihq_nao_cria_outra(espiao):
    ex_id = nova_execucao("126-10010")  # simulador: final 0 = já tem IHQ no apLIS
    confirmar_tudo(worker(espiao), ex_id)
    c = casos(ex_id)["126-10010"]
    assert c.status == StatusCaso.ja_existente and re.match(r"^7\d{2}-\d+$", c.ihq_criada)
    assert "criar_ihq" not in espiao.chamadas


def test_idempotencia_local_entre_execucoes(espiao):
    primeiro = nova_execucao("126-10001")
    confirmar_tudo(worker(espiao), primeiro)
    segundo = nova_execucao("126-10001")
    confirmar_tudo(worker(espiao), segundo)
    assert casos(segundo)["126-10001"].status == StatusCaso.ja_existente
    assert espiao.chamadas.count("criar_ihq") == 1


def test_varias_topografias_usa_a_primeira(espiao):
    ex_id = nova_execucao("126-10007")
    confirmar_tudo(worker(espiao), ex_id)
    c = casos(ex_id)["126-10007"]
    assert c.status == StatusCaso.ok and c.topografia == "Pele da região dorsal"
    assert len(json.loads(c.topografias_encontradas)) == 2


def test_operador_pode_trocar_topografia_de_caso_com_erro(espiao, logado):
    ex_id = nova_execucao("126-10009")
    w = worker(espiao)
    confirmar_tudo(w, ex_id)
    c = casos(ex_id)["126-10009"]
    r = logado.post(f"/api/v1/casos/{c.id}/topografia", json={"topografia": "Linfonodo axilar"})
    assert r.status_code == 200 and r.json()["status"] == "na_fila"


def test_nao_encontrado_vira_erro_e_segue_para_o_proximo(espiao):
    ex_id = nova_execucao("126-10009", "126-10001")
    confirmar_tudo(worker(espiao), ex_id)
    cs = casos(ex_id)
    assert cs["126-10009"].status == StatusCaso.erro and cs["126-10009"].erro_tipo == "nao_encontrado"
    assert cs["126-10001"].status == StatusCaso.ok


def test_recusar_gravacao(espiao):
    ex_id = nova_execucao("126-10001")
    confirmar_tudo(worker(espiao), ex_id, recusar_etapa=SALVAR)
    c = casos(ex_id)["126-10001"]
    assert c.status == StatusCaso.erro and c.erro_tipo == "recusado"
    assert "salvar_tecnica" not in espiao.chamadas


def test_retoma_depois_de_reiniciar_sem_duplicar(espiao):
    ex_id = nova_execucao("126-10001")
    w = worker(espiao)
    for _ in range(50):  # avança até criar a IHQ e parar na confirmação seguinte
        w.ciclo()
        c = casos(ex_id)["126-10001"]
        if c.status == StatusCaso.aguardando_confirmacao:
            if c.etapa_atual >= ADMISSAO:
                break
            with Session(get_engine()) as s:
                sv.emitir(s, TipoComando.confirmar, ex_id, "joao", caso_id=c.id, etapa=c.aguardando_etapa)
    assert casos(ex_id)["126-10001"].ihq_criada
    confirmar_tudo(worker(espiao), ex_id)  # "reinicia" o worker: novo objeto, mesmo banco
    assert casos(ex_id)["126-10001"].status == StatusCaso.ok
    assert espiao.chamadas.count("criar_ihq") == 1


def test_cancelar(espiao):
    ex_id = nova_execucao("126-10001", "126-10002")
    w = worker(espiao)
    w.ciclo()
    with Session(get_engine()) as s:
        sv.emitir(s, TipoComando.cancelar, ex_id, "joao")
    w.ciclo()
    with Session(get_engine()) as s:
        assert s.get(Execucao, ex_id).status == StatusExecucao.cancelada
    assert all(c.status == StatusCaso.cancelado for c in casos(ex_id).values())


def test_automatico_por_padrao_roda_a_lista_sem_parar(espiao):
    ex_id = nova_execucao("126-10001", "126-10002", "126-10010")
    w = worker(espiao, confirmar=False)
    for _ in range(100):
        w.ciclo()
        cs = casos(ex_id)
        assert all(c.status != StatusCaso.aguardando_confirmacao for c in cs.values())
        with Session(get_engine()) as s:
            if s.get(Execucao, ex_id).status == StatusExecucao.concluida:
                break
    cs = casos(ex_id)
    assert cs["126-10001"].status == StatusCaso.ok and cs["126-10002"].status == StatusCaso.ok
    assert cs["126-10010"].status == StatusCaso.ja_existente
    assert espiao.chamadas.count("criar_ihq") == 2


def test_confirmacao_ligada_no_painel(espiao):
    from app.config import carregar_config, salvar_config_editavel
    carregar_config()
    salvar_config_editavel({"confirmar_gravacoes": True})
    ex_id = nova_execucao("126-10001")
    w = worker(espiao, confirmar=False)
    for _ in range(10):
        w.ciclo()
    assert casos(ex_id)["126-10001"].status == StatusCaso.aguardando_confirmacao


def test_pausa_depois_de_erros_seguidos(espiao):
    ex_id = nova_execucao("126-10009", "126-10019", "126-10029", "126-10001")
    w = worker(espiao, confirmar=False)
    for _ in range(30):
        w.ciclo()
    with Session(get_engine()) as s:
        assert s.get(Execucao, ex_id).status == StatusExecucao.pausada
    cs = casos(ex_id)
    assert cs["126-10001"].status == StatusCaso.na_fila  # não seguiu depois da pausa
    assert "criar_ihq" not in espiao.chamadas


def test_etapas_que_gravam():
    assert [e.nome for e in ETAPAS if e.grava] == ["Criar requisição de IHQ", "Mudar status para Imunopatologia",
                                                   "Salvar a Técnica", "Mudar status para Microscopia",
                                                   "Preencher diagnóstico e laudo microscópico",
                                                   "Marcar interpretação dos anticorpos"]


def test_reinicio_antes_de_salvar_refaz_formulario_e_pede_nova_confirmacao(espiao):
    ex_id = nova_execucao("126-10001")
    w = worker(espiao)
    for _ in range(60):
        w.ciclo()
        c = casos(ex_id)["126-10001"]
        if c.status == StatusCaso.aguardando_confirmacao:
            if c.aguardando_etapa == SALVAR:
                break
            with Session(get_engine()) as s:
                sv.emitir(s, TipoComando.confirmar, ex_id, "joao", caso_id=c.id, etapa=c.aguardando_etapa)
    assert espiao.chamadas.count("preencher_tecnica") == 1
    novo = worker(espiao)  # worker reiniciou: o formulário aberto no navegador se perdeu
    with Session(get_engine()) as s:
        sv.emitir(s, TipoComando.confirmar, ex_id, "joao", caso_id=c.id, etapa=SALVAR)
    for _ in range(10):
        novo.ciclo()
        if casos(ex_id)["126-10001"].status == StatusCaso.aguardando_confirmacao:
            break
    c = casos(ex_id)["126-10001"]
    assert espiao.chamadas.count("preencher_tecnica") == 2
    assert "salvar_tecnica" not in espiao.chamadas
    assert c.status == StatusCaso.aguardando_confirmacao and c.aguardando_etapa == SALVAR


def test_supervisor_fixo_da_configuracao(espiao):
    ex_id = nova_execucao("126-10001")
    confirmar_tudo(worker(espiao), ex_id)
    assert casos(ex_id)["126-10001"].patologista_supervisor == "Lucas Neves de Martins Moraes"


def test_supervisor_vazio_usa_o_do_laudo(espiao):
    from app.config import salvar_config_editavel
    salvar_config_editavel({"patologista_supervisor": ""})
    ex_id = nova_execucao("126-10001")
    confirmar_tudo(worker(espiao), ex_id)
    assert casos(ex_id)["126-10001"].patologista_supervisor == "[PATOLOGISTA RESPONSÁVEL]"


def test_status_micro_ja_aplicado_nao_muda_de_novo(espiao):
    """Depois do Salvar o apLIS pode já ter levado a IHQ para Microscopia: o robô só confere."""
    from app.etapas import STATUS_MICRO
    ex_id = nova_execucao("126-10001")
    w = worker(espiao, confirmar=False)
    for _ in range(60):
        w.ciclo()
        c = casos(ex_id)["126-10001"]
        if c.etapa_atual >= STATUS_MICRO - 1:
            break
    espiao.status_atual = lambda ihq: "Microscopia"  # type: ignore[method-assign]
    espiao.chamadas.clear()
    for _ in range(5):
        w.ciclo()
    assert "mudar_status" not in espiao.chamadas
    assert casos(ex_id)["126-10001"].status == StatusCaso.ok


def test_heartbeat_em_uso_nao_derruba_o_ciclo(espiao, monkeypatch):
    """Windows: o replace do heartbeat falha se a API estiver lendo o arquivo. Isso não pode fechar
    o navegador nem fazer o robô refazer o formulário já liberado."""
    from pathlib import Path
    from app.etapas import SALVAR
    ex_id = nova_execucao("126-10001")
    w = worker(espiao)
    for _ in range(60):
        w.ciclo()
        c = casos(ex_id)["126-10001"]
        if c.status == StatusCaso.aguardando_confirmacao:
            if c.aguardando_etapa == SALVAR:
                break
            with Session(get_engine()) as s:
                sv.emitir(s, TipoComando.confirmar, ex_id, "joao", caso_id=c.id, etapa=c.aguardando_etapa)
    with Session(get_engine()) as s:
        sv.emitir(s, TipoComando.confirmar, ex_id, "joao", caso_id=c.id, etapa=SALVAR)

    def falha(self, alvo):
        raise PermissionError("arquivo em uso")
    monkeypatch.setattr(Path, "replace", falha)
    w.ciclo()
    monkeypatch.undo()
    assert espiao.chamadas.count("preencher_tecnica") == 1
    assert "salvar_tecnica" in espiao.chamadas


def test_health_mostra_confirmacao_forcada_pelo_servidor(espiao):
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    assert c.get("/api/v1/health").json()["confirmacao_forcada"] is False
    worker(espiao, confirmar=True).heartbeat()
    assert c.get("/api/v1/health").json()["confirmacao_forcada"] is True
    worker(espiao, confirmar=False).heartbeat()
    assert c.get("/api/v1/health").json()["confirmacao_forcada"] is False
