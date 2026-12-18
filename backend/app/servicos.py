"""Regras de negócio usadas pelos endpoints e pelo worker."""
from __future__ import annotations

import json
from collections import Counter

from sqlmodel import Session, select

from .entrada import ResultadoEntrada
from .models import Caso, Comando, Evento, Execucao, StatusCaso, StatusExecucao, TipoComando, agora
from .schemas import CasoDetalhe, CasoOut, Contadores, EventoOut, ExecucaoDetalhe, ExecucaoOut

ATIVAS = (StatusExecucao.na_fila, StatusExecucao.executando, StatusExecucao.pausada)
FINAIS_CASO = (StatusCaso.ok, StatusCaso.ja_existente, StatusCaso.cancelado)


def _linha(local: str) -> int | None:
    partes = local.split()
    return int(partes[1]) if len(partes) > 1 and partes[0] == "linha" and partes[1].isdigit() else None


def criar_execucao(session: Session, usuario: str, arquivo: str | None, originais: list[tuple[str, int | None]],
                   painel: list[str], modo: str) -> Execucao:
    ex = Execucao(iniciada_por=usuario, origem_arquivo=arquivo, modo=modo)
    session.add(ex)
    session.flush()
    for original, linha in originais:
        session.add(Caso(execucao_id=ex.id, original=original, linha_planilha=linha, anticorpos=json.dumps(painel, ensure_ascii=False)))
    session.commit()
    session.refresh(ex)
    return ex


def criar_execucao_de_lista(session: Session, usuario: str, arquivo: str, res: ResultadoEntrada,
                            painel: list[str], modo: str) -> Execucao:
    return criar_execucao(session, usuario, arquivo, [(i.numero, _linha(i.local)) for i in res.casos], painel, modo)


def execucao_ativa(session: Session, exceto: int | None = None) -> Execucao | None:
    q = select(Execucao).where(Execucao.status.in_(ATIVAS))  # type: ignore[attr-defined]
    if exceto is not None:
        q = q.where(Execucao.id != exceto)
    return session.exec(q.order_by(Execucao.id)).first()


def ihq_existente(session: Session, original: str, exceto_caso: int | None = None) -> Caso | None:
    """Idempotência local (RF-06): outro caso deste original que já criou IHQ."""
    q = select(Caso).where(Caso.original == original, Caso.ihq_criada.is_not(None))  # type: ignore[union-attr]
    if exceto_caso is not None:
        q = q.where(Caso.id != exceto_caso)
    return session.exec(q.order_by(Caso.id)).first()


def contadores(casos: list[Caso]) -> Contadores:
    c = Counter(x.status.value for x in casos)
    return Contadores(total=len(casos), na_fila=c["na_fila"], executando=c["executando"] + c["aguardando_confirmacao"],
                      ok=c["ok"], erro=c["erro"], pendente=c["pendente"], ja_existente=c["ja_existente"],
                      cancelado=c["cancelado"])


def casos_da_execucao(session: Session, execucao_id: int) -> list[Caso]:
    return list(session.exec(select(Caso).where(Caso.execucao_id == execucao_id).order_by(Caso.id)))


def caso_out(c: Caso) -> CasoOut:
    return CasoOut(id=c.id, execucao_id=c.execucao_id, original=c.original, linha_planilha=c.linha_planilha,
                   ihq_criada=c.ihq_criada, anticorpos=json.loads(c.anticorpos or "[]"), topografia=c.topografia,
                   topografias_encontradas=json.loads(c.topografias_encontradas or "[]"),
                   patologista_supervisor=c.patologista_supervisor, status=c.status, etapa_atual=c.etapa_atual,
                   aguardando_etapa=c.aguardando_etapa, tentativas=c.tentativas, erro_tipo=c.erro_tipo,
                   erro_msg=c.erro_msg, atualizado_em=c.atualizado_em)


def caso_detalhe(session: Session, c: Caso) -> CasoDetalhe:
    eventos = session.exec(select(Evento).where(Evento.caso_id == c.id).order_by(Evento.id)).all()
    return CasoDetalhe(**caso_out(c).model_dump(), eventos=[
        EventoOut(id=e.id, etapa=e.etapa, nome_etapa=e.nome_etapa, inicio=e.inicio, fim=e.fim, resultado=e.resultado,
                  mensagem=e.mensagem, tem_captura=bool(e.captura_path)) for e in eventos])


def _campos(ex: Execucao) -> dict:
    # getattr recarrega atributos expirados depois de um commit (model_dump não recarrega)
    # a credencial cifrada do apLIS nunca sai do servidor
    return {k: getattr(ex, k) for k in Execucao.model_fields if k != "aplis_credencial"}


def execucao_out(session: Session, ex: Execucao) -> ExecucaoOut:
    return ExecucaoOut(**_campos(ex), contadores=contadores(casos_da_execucao(session, ex.id)))


def execucao_detalhe(session: Session, ex: Execucao, avisos: list[str] | None = None) -> ExecucaoDetalhe:
    casos = casos_da_execucao(session, ex.id)
    return ExecucaoDetalhe(**_campos(ex), contadores=contadores(casos), casos=[caso_out(c) for c in casos],
                           avisos=avisos or [])


def emitir(session: Session, tipo: TipoComando, execucao_id: int, usuario: str,
           caso_id: int | None = None, etapa: int | None = None) -> Comando:
    cmd = Comando(tipo=tipo, execucao_id=execucao_id, caso_id=caso_id, etapa=etapa, criado_por=usuario)
    session.add(cmd)
    session.commit()
    return cmd


def reprocessar_erros(session: Session, ex: Execucao) -> int:
    """RF-19: devolve à fila os casos com erro, mantendo a etapa concluída para retomar sem duplicar."""
    n = 0
    for c in casos_da_execucao(session, ex.id):
        if c.status == StatusCaso.erro:
            c.status, c.erro_tipo, c.erro_msg, c.tentativas, c.atualizado_em = StatusCaso.na_fila, None, None, 0, agora()
            session.add(c)
            n += 1
    if n:
        ex.status, ex.fim = StatusExecucao.na_fila, None
        session.add(ex)
    session.commit()
    return n
