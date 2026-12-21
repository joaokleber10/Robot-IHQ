"""Laço do worker. Cada chamada de `ciclo()` faz no máximo uma etapa de um caso.

Estado de tudo fica no SQLite, então o worker pode ser reiniciado a qualquer
momento e retoma da última etapa concluída (RF-11).

Por padrão o robô roda sozinho, do início ao fim da lista. Com
"confirmar_gravacoes" ligado no painel (ou ROBO_CONFIRMAR=1 no servidor), ele
para antes de cada etapa que grava no apLIS e espera alguém liberar.
Proteções do modo automático: checagem de IHQ já existente antes de criar,
etapas que gravam nunca são repetidas sozinhas, e a execução pausa depois de
N casos seguidos com erro.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlmodel import Session, select

from app import servicos as sv
from app.credenciais import decifrar
from app.config import Settings, carregar_config
from app.db import get_engine
from app.entrada import prefixo_do_ano
from app.etapas import (ADMISSAO, CONFERIR, DIAGNOSTICO, ETAPAS, INTERPRETAR, LAMINAS, LER_LAUDO, PREENCHER, SALVAR, STATUS_IMUNO,
                        STATUS_MICRO, VALIDAR, proxima_etapa)
from app.models import Caso, Comando, Evento, Execucao, StatusCaso, StatusExecucao, TipoComando, agora

from .erros import ErroRobo
from .executor import Executor

log = logging.getLogger("robo_ihq.worker")
PENDENTES = (StatusCaso.executando, StatusCaso.aguardando_confirmacao, StatusCaso.na_fila)


class Worker:
    def __init__(self, settings: Settings, fabrica: Callable[[dict], Executor], forcar_confirmacao: bool = False):
        self.s = settings
        self.fabrica = fabrica
        self.forcar_confirmacao = forcar_confirmacao  # ROBO_CONFIRMAR=1 no servidor vale acima do painel
        self.executor: Executor | None = None
        self._execucao_executor: int | None = None
        self._ultima_limpeza = 0.0
        self._formulario_de: int | None = None  # caso cujo formulário da Técnica está aberto e não salvo
        self._info_gravada = False

    # ------------------------------------------------------------------ infraestrutura

    def heartbeat(self) -> None:
        self.s.dados_dir.mkdir(parents=True, exist_ok=True)
        arq = self.s.dados_dir / "worker.heartbeat"
        tmp = arq.with_suffix(".tmp")
        try:
            tmp.write_text(str(datetime.now(timezone.utc).timestamp()))
            tmp.replace(arq)
            if not self._info_gravada:  # a API lê para mostrar no painel se a confirmação é obrigatória
                (self.s.dados_dir / "worker.info").write_text(
                    json.dumps({"confirmacao_forcada": self.forcar_confirmacao}), encoding="utf-8")
                self._info_gravada = True
        except OSError:  # no Windows o replace falha se a API estiver lendo o arquivo nesse instante
            log.debug("Heartbeat não gravado nesta volta", exc_info=True)

    def _log(self, ex_id: int, **dados) -> None:
        """Log estruturado por execução (RF-21). Só números de caso, sem dados de paciente."""
        self.s.logs_dir.mkdir(parents=True, exist_ok=True)
        dados = {"quando": agora().isoformat(), **dados}
        with open(self.s.logs_dir / f"execucao-{ex_id}.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(dados, ensure_ascii=False) + "\n")

    def limpar_antigos(self, forcar: bool = False) -> int:
        """RNF-06: apaga capturas e logs além do prazo de retenção."""
        if not forcar and time.monotonic() - self._ultima_limpeza < 3600:
            return 0
        self._ultima_limpeza = time.monotonic()
        limite = (datetime.now(timezone.utc) - timedelta(days=self.s.retencao_dias)).timestamp()
        n = 0
        for pasta in (self.s.capturas_dir, self.s.logs_dir):
            if not pasta.exists():
                continue
            for arq in pasta.rglob("*"):
                try:
                    if arq.is_file() and arq.stat().st_mtime < limite:
                        arq.unlink(missing_ok=True)
                        n += 1
                except OSError:  # arquivo em uso (Windows): tenta na próxima limpeza
                    continue
        return n

    def _captura(self, caso: Caso, etapa: int, motivo: str) -> str | None:
        if not self.executor:
            return None
        rel = Path(f"execucao-{caso.execucao_id}") / f"caso-{caso.id}-etapa-{etapa}-{motivo}-{int(time.time())}.png"
        return str(rel) if self.executor.capturar(self.s.capturas_dir / rel) else None

    def _fechar_executor(self) -> None:
        if self.executor:
            try:
                self.executor.fechar()
            except Exception:  # noqa: BLE001
                log.exception("Falha ao fechar o executor")
        self.executor, self._execucao_executor, self._formulario_de = None, None, None

    def _garantir_executor(self, ex: Execucao) -> Executor:
        if self.executor is None or self._execucao_executor != ex.id:
            self._fechar_executor()
            cfg = carregar_config()
            cfg["_aplis_credencial"] = ex.aplis_credencial  # cifrada; a fábrica real decifra na hora de abrir
            self.executor = self.fabrica(cfg)
            self._execucao_executor = ex.id
            self.executor.abrir()
        return self.executor

    # ------------------------------------------------------------------ comandos do painel

    def _consumir_comandos(self, session: Session) -> None:
        cmds = session.exec(select(Comando).where(Comando.consumido_em.is_(None)).order_by(Comando.id)).all()  # type: ignore[union-attr]
        for cmd in cmds:
            cmd.consumido_em = agora()
            session.add(cmd)
            ex = session.get(Execucao, cmd.execucao_id)
            if not ex:
                continue
            if cmd.tipo == TipoComando.pausar and ex.status in (StatusExecucao.na_fila, StatusExecucao.executando):
                ex.status = StatusExecucao.pausada
            elif cmd.tipo == TipoComando.retomar and ex.status == StatusExecucao.pausada:
                ex.status = StatusExecucao.executando
            elif cmd.tipo == TipoComando.cancelar and ex.status in sv.ATIVAS:
                ex.status, ex.fim, ex.aplis_credencial = StatusExecucao.cancelada, agora(), None
                for c in sv.casos_da_execucao(session, ex.id):
                    if c.status in PENDENTES:
                        etapa = ETAPAS[c.etapa_atual].nome if c.etapa_atual >= 0 else "antes de começar"
                        c.status, c.aguardando_etapa, c.atualizado_em = StatusCaso.cancelado, None, agora()
                        c.erro_msg = f"Cancelado pelo operador (última etapa concluída: {etapa})."
                        session.add(c)
                self._fechar_executor()
            elif cmd.tipo in (TipoComando.confirmar, TipoComando.recusar) and cmd.caso_id:
                c = session.get(Caso, cmd.caso_id)
                if not c or c.status != StatusCaso.aguardando_confirmacao or c.aguardando_etapa != cmd.etapa:
                    continue
                ev = session.exec(select(Evento).where(Evento.caso_id == c.id, Evento.etapa == cmd.etapa,
                                                       Evento.resultado == "aguardando")).first()
                if cmd.tipo == TipoComando.confirmar:
                    c.status = StatusCaso.executando  # aguardando_etapa fica = etapa liberada
                    if ev:
                        ev.resultado, ev.fim, ev.mensagem = "ok", agora(), f"Liberado por {cmd.criado_por}."
                else:
                    c.status, c.aguardando_etapa = StatusCaso.erro, None
                    if self._formulario_de == c.id:
                        self._formulario_de = None
                    c.erro_tipo, c.erro_msg = "recusado", f"{cmd.criado_por} recusou: {ETAPAS[cmd.etapa].nome}."
                    if ev:
                        ev.resultado, ev.fim, ev.mensagem = "erro", agora(), c.erro_msg
                c.atualizado_em = agora()
                session.add(c)
                if ev:
                    session.add(ev)
                self._log(ex.id, caso=c.original, etapa=cmd.etapa, evento=cmd.tipo.value, por=cmd.criado_por)
            session.add(ex)
        session.commit()

    # ------------------------------------------------------------------ laço

    def ciclo(self) -> bool:
        """Executa no máximo uma etapa. Devolve True se fez algo (para o laço não dormir)."""
        self.heartbeat()
        self.limpar_antigos()
        with Session(get_engine()) as session:
            self._consumir_comandos(session)
            ex = sv.execucao_ativa(session)
            if not ex:
                self._fechar_executor()
                return False
            if ex.status == StatusExecucao.pausada:
                return False
            if ex.status == StatusExecucao.na_fila:
                ex.status = StatusExecucao.executando
                session.add(ex)
                session.commit()
                self._log(ex.id, evento="inicio", modo=ex.modo)
            caso = session.exec(select(Caso).where(Caso.execucao_id == ex.id, Caso.status.in_(PENDENTES))  # type: ignore[attr-defined]
                                .order_by(Caso.id)).first()
            if not caso:
                ex.status, ex.fim, ex.aplis_credencial = StatusExecucao.concluida, agora(), None
                session.add(ex)
                session.commit()
                self._log(ex.id, evento="fim", **sv.contadores(sv.casos_da_execucao(session, ex.id)).model_dump())
                self._fechar_executor()
                return True
            if caso.status == StatusCaso.aguardando_confirmacao:
                return False
            return self._passo(session, ex, caso)

    def rodar(self, intervalo: float = 1.0) -> None:  # pragma: no cover - laço infinito
        log.info("Worker iniciado (modo %s%s)", self.s.robo_modo, ", confirmação forçada" if self.forcar_confirmacao else "")
        while True:
            try:
                if not self.ciclo():
                    time.sleep(intervalo)
            except Exception:  # noqa: BLE001
                # Erros do apLIS são tratados dentro de _passo. Aqui só caem falhas de infraestrutura
                # (arquivo, banco): o navegador fica aberto para não perder o formulário não salvo.
                log.exception("Erro no ciclo do worker")
                time.sleep(5)

    # ------------------------------------------------------------------ uma etapa

    def _passo(self, session: Session, ex: Execucao, caso: Caso) -> bool:
        etapa = proxima_etapa(caso.etapa_atual, formulario_aberto=self._formulario_de == caso.id)
        if etapa >= len(ETAPAS):
            self._finalizar(session, caso, StatusCaso.ok)
            return True
        info = ETAPAS[etapa]
        cfg = carregar_config()
        confirmar = self.forcar_confirmacao or bool(cfg.get("confirmar_gravacoes", False))
        liberada = caso.aguardando_etapa == etapa and caso.status == StatusCaso.executando
        if info.grava and confirmar and not liberada:
            return self._pedir_confirmacao(session, ex, caso, etapa)

        caso.status, caso.atualizado_em = StatusCaso.executando, agora()
        ev = Evento(caso_id=caso.id, etapa=etapa, nome_etapa=info.nome)
        session.add(caso)
        session.add(ev)
        session.commit()
        try:
            exe = self._garantir_executor(ex)
            fim = self._executar(exe, cfg, caso, etapa)
        except ErroRobo as e:
            self._falha(session, ex, caso, ev, etapa, e, int(cfg.get("max_tentativas", 2)))
            self._pausar_se_erros_seguidos(session, ex, int(cfg.get("pausar_apos_erros_seguidos", 3)))
            return True
        except Exception as e:  # noqa: BLE001
            log.exception("Erro inesperado no caso %s", caso.original)
            self._falha(session, ex, caso, ev, etapa, ErroRobo("interno", f"{type(e).__name__}: {e}"), 0)
            self._pausar_se_erros_seguidos(session, ex, int(cfg.get("pausar_apos_erros_seguidos", 3)))
            return True

        if etapa == PREENCHER:
            self._formulario_de = caso.id
        elif etapa == SALVAR:
            self._formulario_de = None
        if info.grava:  # registro da tela depois de gravar (só no modo real)
            ev.captura_path = self._captura(caso, etapa, "depois")
        ev.resultado, ev.fim, ev.mensagem = "ok", agora(), fim.get("mensagem")
        caso.aguardando_etapa, caso.tentativas = None, 0
        caso.etapa_atual = etapa - 1 if fim.get("final") == StatusCaso.pendente else etapa
        caso.atualizado_em = agora()
        session.add(ev)
        session.add(caso)
        session.commit()
        self._log(ex.id, caso=caso.original, ihq=caso.ihq_criada, etapa=etapa, resultado="ok", msg=fim.get("mensagem"))
        if fim.get("final"):
            self._finalizar(session, caso, fim["final"], fim.get("mensagem"))
        return True

    def _executar(self, exe: Executor, cfg: dict, caso: Caso, etapa: int) -> dict:
        """Roda uma etapa. Pode devolver {'final': StatusCaso, 'mensagem': str}."""
        if etapa == VALIDAR:
            exe.validar_origem(caso.original)
            outro = sv_ihq_local(caso)
            if outro:
                caso.ihq_criada = outro
                return {"final": StatusCaso.ja_existente, "mensagem": f"IHQ {outro} já criada pelo robô para este caso."}
            existente = exe.buscar_ihq_existente(caso.original)
            if existente:
                caso.ihq_criada = existente
                return {"final": StatusCaso.ja_existente, "mensagem": f"O caso já tem a IHQ {existente} no apLIS. Nada foi criado."}
            return {"mensagem": "Caso de origem encontrado e sem IHQ aberta."}

        if etapa == LER_LAUDO:
            dados = exe.ler_laudo(caso.original)
            caso.topografias_encontradas = json.dumps(dados.topografias, ensure_ascii=False)
            fixo = (cfg.get("patologista_supervisor") or "").strip()
            caso.patologista_supervisor = fixo or dados.patologista
            if not caso.patologista_supervisor:
                raise ErroRobo("dado_ausente", "O laudo de origem não informa o patologista responsável.")
            if caso.topografia:  # escolhida pelo operador no painel
                return {"mensagem": f"Topografia escolhida no painel: {caso.topografia}."}
            if not dados.topografias:
                return {"final": StatusCaso.pendente, "mensagem": dados.motivo_pendencia()}
            # Decisão do João (18/12): com mais de uma topografia, usa a primeira (como na IHQ manual).
            caso.topografia = dados.topografias[0]
            outras = dados.topografias[1:]
            extra = f" O laudo também tem: {', '.join(outras)}." if outras else ""
            return {"mensagem": f"Topografia: {caso.topografia}.{extra}"}

        if etapa == ADMISSAO:
            # Antes de criar, confere de novo: se uma tentativa anterior criou a IHQ e caiu, adota a existente.
            existente = exe.buscar_ihq_existente(caso.original)
            if existente:
                caso.ihq_criada = existente
                return {"mensagem": f"Encontrei a IHQ {existente} já aberta para este caso; segui com ela sem criar outra."}
            caso.ihq_criada = exe.criar_ihq(caso.original)
            return {"mensagem": f"IHQ {caso.ihq_criada} criada."}

        ihq = caso.ihq_criada
        if not ihq:
            raise ErroRobo("interno", "Caso sem número de IHQ; reprocessar desde a Admissão.")
        if etapa == STATUS_IMUNO:
            exe.mudar_status(ihq, cfg["status_tecnica"])
            self._conferir_status(exe, ihq, cfg["status_tecnica"])
            return {"mensagem": f"Status: {cfg['status_tecnica']} (conferido na API)."}
        if etapa == PREENCHER:
            exe.preencher_tecnica(ihq, caso.original, caso.patologista_supervisor or "", caso.topografia or "")
            return {"mensagem": "Patologista supervisor, procedimento, topografia e parecer preenchidos."}
        if etapa == LAMINAS:
            acs = json.loads(caso.anticorpos or "[]")
            exe.incluir_laminas(ihq, acs)
            return {"mensagem": f"{len(acs)} lâminas: {', '.join(acs)}."}
        if etapa == SALVAR:
            exe.salvar_tecnica(ihq)
            return {"mensagem": "Técnica salva."}
        if etapa == STATUS_MICRO:
            if exe.status_atual(ihq).strip().casefold() == cfg["status_final"].strip().casefold():
                return {"mensagem": f"A {ihq} já estava em {cfg['status_final']} (conferido na API)."}
            exe.mudar_status(ihq, cfg["status_final"])
            self._conferir_status(exe, ihq, cfg["status_final"])
            return {"mensagem": f"Status: {cfg['status_final']} (conferido na API)."}
        if etapa == DIAGNOSTICO:
            # Pedido do João (18/12): Diagnóstico Microscópico "2 - CEC"; no Laudo Microscópico, uma linha em
            # branco, o modelo @IHQ-Geral e, abaixo, o laudo microscópico do caso de origem (lido na API).
            laudo = exe.ler_laudo(caso.original).laudo_micro(caso.topografia)
            if not laudo:
                raise ErroRobo("dado_ausente", f"O caso {caso.original} não tem laudo microscópico na API do apLIS.")
            diag = cfg.get("diagnostico_micro", "2 - CEC")
            gravou = exe.preencher_diagnostico(ihq, diag, cfg.get("modelo_laudo_micro", "@IHQ-Geral"), laudo)
            if not gravou:
                return {"mensagem": f"Diagnóstico e laudo microscópico já estavam preenchidos na {ihq}."}
            return {"mensagem": f"Diagnóstico {diag} e laudo microscópico (modelo + laudo do {caso.original}) gravados."}
        if etapa == INTERPRETAR:
            primeira = cfg.get("interpretacao_primeira", "Negativo")
            demais = cfg.get("interpretacao_demais", "Positivo")
            n = exe.marcar_interpretacao(ihq, primeira, demais)
            return {"mensagem": f"Interpretação na Microscopia: 1º anticorpo {primeira}, demais {demais} ({n} linhas)."}
        if etapa == CONFERIR:
            self._conferir_status(exe, ihq, cfg["status_final"])
            return {"final": StatusCaso.ok, "mensagem": f"{ihq} na {cfg['status_final']}."}
        raise ErroRobo("interno", f"Etapa desconhecida: {etapa}")

    @staticmethod
    def _conferir_status(exe: Executor, ihq: str, esperado: str) -> None:
        """Compara a situação exata: "Microscopia - Seleção de Anticorpo" não vale como "Microscopia"."""
        atual = exe.status_atual(ihq)
        if atual.strip().casefold() != esperado.strip().casefold():
            raise ErroRobo("conferir", f"A {ihq} está em \"{atual}\" no apLIS, e o esperado era \"{esperado}\". "
                                       "Confira antes de reprocessar.")

    def _pedir_confirmacao(self, session: Session, ex: Execucao, caso: Caso, etapa: int) -> bool:
        if self.executor is None and ex.modo == "real":
            try:  # só para a captura da tela; um erro aqui aparece de novo, tratado, quando a etapa rodar
                self._garantir_executor(ex)
            except ErroRobo:
                self._fechar_executor()
        caso.status, caso.aguardando_etapa, caso.atualizado_em = StatusCaso.aguardando_confirmacao, etapa, agora()
        ev = Evento(caso_id=caso.id, etapa=etapa, nome_etapa=ETAPAS[etapa].nome, resultado="aguardando",
                    mensagem="Aguardando confirmação no painel para gravar no apLIS.",
                    captura_path=self._captura(caso, etapa, "antes"))
        session.add(caso)
        session.add(ev)
        session.commit()
        self._log(ex.id, caso=caso.original, etapa=etapa, evento="aguardando_confirmacao")
        return True

    def _falha(self, session: Session, ex: Execucao, caso: Caso, ev: Evento, etapa: int, e: ErroRobo, max_t: int) -> None:
        ev.resultado, ev.fim, ev.mensagem = "erro", agora(), e.mensagem
        ev.captura_path = self._captura(caso, etapa, "erro")
        caso.tentativas += 1
        # Etapas que gravam nunca são repetidas sozinhas: precisam de nova confirmação.
        repetir = e.transitorio and not ETAPAS[etapa].grava and caso.tentativas <= max_t
        if etapa in (PREENCHER, LAMINAS, SALVAR):  # formulário não salvo: recomeça do Preencher
            caso.etapa_atual = min(caso.etapa_atual, PREENCHER - 1)
            self._formulario_de = None
        if repetir:
            caso.status = StatusCaso.na_fila
        elif e.tipo == "conferir":  # não é falha: o robô não decide sozinho e deixa para o operador
            caso.status, caso.erro_tipo, caso.erro_msg = StatusCaso.pendente, e.tipo, e.mensagem
        else:
            caso.status, caso.erro_tipo, caso.erro_msg = StatusCaso.erro, e.tipo, e.mensagem
        caso.aguardando_etapa, caso.atualizado_em = None, agora()
        session.add(ev)
        session.add(caso)
        session.commit()
        self._log(ex.id, caso=caso.original, etapa=etapa, resultado="erro", tipo=e.tipo, msg=e.mensagem, repetir=repetir)
        if e.tipo == "login" or not repetir:
            self._fechar_executor()  # reabre limpo no próximo caso
        if e.tipo == "login":  # sem login nada anda: pausa e avisa no painel
            ex.status = StatusExecucao.pausada
            session.add(ex)
            session.commit()
        if repetir:
            time.sleep(min(2 ** caso.tentativas, 30) if self.s.robo_modo == "real" else 0)

    def _pausar_se_erros_seguidos(self, session: Session, ex: Execucao, limite: int) -> None:
        """Se os últimos `limite` casos terminados deram erro, pausa: provavelmente é a tela, não o caso."""
        if limite <= 0:
            return
        terminados = [c for c in sv.casos_da_execucao(session, ex.id)
                      if c.status in (StatusCaso.ok, StatusCaso.erro, StatusCaso.pendente, StatusCaso.ja_existente)]
        ultimos = sorted(terminados, key=lambda c: c.atualizado_em)[-limite:]
        if len(ultimos) == limite and all(c.status == StatusCaso.erro for c in ultimos):
            session.refresh(ex)
            if ex.status == StatusExecucao.executando:
                ex.status = StatusExecucao.pausada
                session.add(ex)
                session.commit()
                self._log(ex.id, evento="pausa_automatica", motivo=f"{limite} casos seguidos com erro")

    def _finalizar(self, session: Session, caso: Caso, status: StatusCaso, msg: str | None = None) -> None:
        caso.status, caso.aguardando_etapa, caso.atualizado_em = status, None, agora()
        if status == StatusCaso.pendente:
            caso.erro_tipo, caso.erro_msg = "dado_ausente", msg
        else:
            caso.erro_tipo, caso.erro_msg = None, None
        session.add(caso)
        session.commit()


def sv_ihq_local(caso: Caso) -> str | None:
    with Session(get_engine()) as s:
        outro = sv.ihq_existente(s, caso.original, exceto_caso=caso.id)
        return outro.ihq_criada if outro else None


def fabrica_padrao(settings: Settings) -> Callable[[dict], Executor]:
    if settings.robo_modo == "real":
        from .aplis_telas import AplisTelas

        def real(cfg: dict) -> Executor:
            usuario, senha, perfil = settings.aplis_usuario, settings.aplis_senha, settings.perfil_dir
            if cfg.get("_aplis_credencial"):  # login do apLIS de quem iniciou a lista
                par = decifrar(cfg["_aplis_credencial"])
                if not par:
                    raise ErroRobo("login", "Não consegui ler o login do apLIS desta lista. Entre de novo no painel e "
                                            "reprocesse.")
                usuario, senha = par
                # Um perfil de navegador por login: a sessão de uma pessoa nunca é usada por outra.
                if usuario != settings.aplis_usuario:
                    perfil = settings.perfil_dir / f"usuario-{re.sub(r'[^A-Za-z0-9_.-]', '_', usuario)}"
            return AplisTelas(cfg, usuario, senha, perfil,
                              headless=os.environ.get("ROBO_HEADLESS", "1") == "1",
                              executavel=os.environ.get("CHROMIUM_PATH") or None)
        return real
    from .executor import Simulador
    espera = float(os.environ.get("SIMULACAO_ESPERA_S", "0.8"))
    return lambda cfg: Simulador(espera_s=espera, prefixo_ihq=prefixo_do_ano(cfg.get("digito_ihq", "7"), agora().year))
