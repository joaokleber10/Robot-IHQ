from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from sqlmodel import Session

from ..auth import usuario_atual
from ..config import get_settings
from ..db import get_session
from ..models import Caso, Evento, Execucao, StatusCaso, StatusExecucao, TipoComando, Usuario, agora
from ..schemas import CasoDetalhe, Confirmacao, Topografia
from .. import servicos as sv

router = APIRouter(tags=["casos"])


def _caso(session: Session, caso_id: int) -> Caso:
    c = session.get(Caso, caso_id)
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Caso não encontrado.")
    return c


@router.get("/casos/{caso_id}", response_model=CasoDetalhe)
def detalhe(caso_id: int, _: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    return sv.caso_detalhe(session, _caso(session, caso_id))


@router.post("/casos/{caso_id}/confirmar", response_model=CasoDetalhe)
def confirmar(caso_id: int, dados: Confirmacao, u: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    """Libera (ou recusa) a etapa que grava no apLIS. O robô fica parado até alguém responder."""
    c = _caso(session, caso_id)
    if c.status != StatusCaso.aguardando_confirmacao or c.aguardando_etapa != dados.etapa:
        raise HTTPException(status.HTTP_409_CONFLICT, "Este caso não está aguardando confirmação desta etapa.")
    sv.emitir(session, TipoComando.confirmar if dados.aprovar else TipoComando.recusar, c.execucao_id, u.nome,
              caso_id=c.id, etapa=dados.etapa)
    return sv.caso_detalhe(session, c)


@router.post("/casos/{caso_id}/topografia", response_model=CasoDetalhe)
def definir_topografia(caso_id: int, dados: Topografia, _: Usuario = Depends(usuario_atual),
                       session: Session = Depends(get_session)):
    """RF-10: o operador escolhe a topografia de um caso pendente e o caso volta para a fila."""
    c = _caso(session, caso_id)
    if c.status not in (StatusCaso.pendente, StatusCaso.na_fila, StatusCaso.erro):
        raise HTTPException(status.HTTP_409_CONFLICT, "A topografia só pode ser definida em caso pendente ou na fila.")
    ex = session.get(Execucao, c.execucao_id)
    outra = sv.execucao_ativa(session, exceto=c.execucao_id)
    if outra and ex and ex.status not in sv.ATIVAS:
        raise HTTPException(status.HTTP_409_CONFLICT, f"A execução #{outra.id} está ativa. Aguarde para reprocessar.")
    c.topografia = dados.topografia.strip()
    c.status, c.erro_tipo, c.erro_msg, c.atualizado_em = StatusCaso.na_fila, None, None, agora()
    session.add(c)
    if ex and ex.status in (StatusExecucao.concluida,):
        ex.status, ex.fim = StatusExecucao.na_fila, None
        session.add(ex)
    session.commit()
    return sv.caso_detalhe(session, c)


@router.get("/eventos/{evento_id}/captura")
def captura(evento_id: int, _: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    ev = session.get(Evento, evento_id)
    if not ev or not ev.captura_path:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sem captura para este evento.")
    base = get_settings().capturas_dir.resolve()
    arq = (base / ev.captura_path).resolve()
    if base not in arq.parents or not arq.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Captura não encontrada.")
    return FileResponse(arq, media_type="image/png", headers={"Cache-Control": "no-store"})
