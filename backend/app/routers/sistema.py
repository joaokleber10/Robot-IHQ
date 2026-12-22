import asyncio
import hashlib
import json
import logging
import os
import signal
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from ..auth import exigir_admin, usuario_atual
from ..config import CHAVES_EDITAVEIS, carregar_config, get_settings, salvar_config_editavel
from ..db import get_engine, get_session
from ..etapas import ETAPAS
from ..models import Usuario
from ..schemas import ConfigEditavel
from .. import servicos as sv

router = APIRouter(tags=["sistema"])
log = logging.getLogger("robo_ihq.sistema")


def arquivo_processos():
    """Gravado pelo windows\\iniciar.ps1 com os PIDs da API e do robô. Sem ele (Docker, dev), não há o que desligar."""
    return get_settings().dados_dir / "processos.json"


def _encerrar(pids: list[int]) -> None:
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)  # no Windows vira TerminateProcess, como o parar.ps1
        except OSError:
            pass


def ler_heartbeat() -> float | None:
    """Segundos desde o último sinal de vida do worker."""
    arq = get_settings().dados_dir / "worker.heartbeat"
    try:
        t = float(arq.read_text().strip())
    except (OSError, ValueError):
        return None
    return max(0.0, datetime.now(timezone.utc).timestamp() - t)


def confirmacao_forcada() -> bool:
    """True se o worker foi iniciado com ROBO_CONFIRMAR=1 (vale acima da opção do painel)."""
    try:
        info = json.loads((get_settings().dados_dir / "worker.info").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return bool(info.get("confirmacao_forcada"))


@router.get("/health")
def health():
    idade = ler_heartbeat()
    online = idade is not None and idade < 30
    return {"ok": True, "modo": get_settings().robo_modo, "worker_online": online,
            "worker_ultimo_sinal_s": idade, "confirmacao_forcada": online and confirmacao_forcada(),
            "pode_desligar": arquivo_processos().is_file()}


@router.post("/sistema/desligar", status_code=202)
def desligar(u: Usuario = Depends(exigir_admin), session: Session = Depends(get_session)):
    """Desliga o robô e o painel, como o atalho "Parar o Robô IHQ". Religar é pelo atalho "Robô IHQ" no PC do robô."""
    arq = arquivo_processos()
    try:
        info = json.loads(arq.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Desligar pelo painel só funciona no robô instalado no Windows. "
                            "Use o atalho Parar o Robô IHQ.") from None
    ativa = sv.execucao_ativa(session)
    log.warning("Robô desligado pelo painel por %s%s.", u.nome,
                f" com a lista {ativa.id} em andamento" if ativa else "")
    robo, api = info.get("robo"), info.get("api")
    eu = os.getpid()
    # Primeiro o robô; a API por último, depois de responder (meio segundo de folga para a resposta sair)
    _encerrar([p for p in (robo,) if isinstance(p, int)])
    def sair():
        try:
            arq.unlink()
        except OSError:
            pass
        _encerrar([p for p in (api,) if isinstance(p, int) and p != eu])
        os._exit(0)
    threading.Timer(0.5, sair).start()
    return {"desligando": True}


@router.get("/etapas")
def etapas(_: Usuario = Depends(usuario_atual)):
    return [{"indice": i, "nome": e.nome, "tela": e.tela, "grava": e.grava} for i, e in enumerate(ETAPAS)]


@router.get("/config", response_model=ConfigEditavel)
def ler_config(_: Usuario = Depends(usuario_atual)):
    cfg = carregar_config()
    return ConfigEditavel(**{k: cfg[k] for k in CHAVES_EDITAVEIS if k in cfg})


@router.put("/config", response_model=ConfigEditavel)
def gravar_config(dados: ConfigEditavel, _: Usuario = Depends(exigir_admin)):
    """RF-25: só administrador altera painel de anticorpos e parâmetros. Vale para as próximas execuções."""
    cfg = salvar_config_editavel(dados.model_dump())
    return ConfigEditavel(**{k: cfg[k] for k in CHAVES_EDITAVEIS if k in cfg})


@router.get("/stream")
async def stream(request: Request, _: Usuario = Depends(usuario_atual)):
    """SSE: envia a execução ativa sempre que algo muda (RF-20)."""
    async def gerar():
        ultimo = None
        tique = 0
        while not await request.is_disconnected():
            with Session(get_engine()) as s:
                ex = sv.execucao_ativa(s)
                dado = sv.execucao_detalhe(s, ex).model_dump(mode="json") if ex else None
            corpo = json.dumps({"execucao": dado, "worker_ultimo_sinal_s": ler_heartbeat()}, ensure_ascii=False)
            h = hashlib.sha1(json.dumps(dado, sort_keys=True).encode()).hexdigest()
            if h != ultimo:
                ultimo = h
                yield f"event: execucao\ndata: {corpo}\n\n"
            elif tique % 15 == 0:
                yield ": ping\n\n"
            tique += 1
            await asyncio.sleep(1)

    return StreamingResponse(gerar(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
