import csv
import io

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlmodel import Session, select

from .. import credenciais
from ..auth import usuario_atual
from ..config import carregar_config, get_settings
from ..db import get_session
from ..entrada import EntradaInvalida, ler_lista
from ..etapas import ETAPAS
from ..models import Caso, Execucao, StatusCaso, StatusExecucao, TipoComando, Usuario, agora
from ..schemas import ExecucaoDetalhe, ExecucaoOut, NumeroCaso
from .. import servicos as sv

router = APIRouter(tags=["execuções"])


def _execucao(session: Session, execucao_id: int) -> Execucao:
    ex = session.get(Execucao, execucao_id)
    if not ex:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Execução não encontrada.")
    return ex


def _anexar_login_aplis(ex: Execucao, u: Usuario) -> None:
    """No modo real a lista roda com o login do apLIS de quem a inicia (cifrado; apagado quando a lista termina).

    Quem entrou com a senha do painel (ex.: admin) usa a conta do .env do servidor, se houver.
    """
    if ex.modo != "real":
        return
    cifrada = credenciais.da_sessao(u.id)
    if cifrada:
        ex.aplis_usuario, ex.aplis_credencial = (credenciais.decifrar(cifrada) or ("", ""))[0], cifrada
        return
    s = get_settings()
    if s.aplis_usuario and s.aplis_senha:
        ex.aplis_usuario, ex.aplis_credencial = s.aplis_usuario, None
        return
    if u.origem == "aplis":  # a senha fica só na memória da API: some quando o robô é reiniciado
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "O robô foi reiniciado e não guarda a sua senha do apLIS. Clique em Sair e entre de novo.")
    raise HTTPException(status.HTTP_409_CONFLICT,
                        "Para rodar no apLIS real, saia e entre no painel com o seu usuário e senha do apLIS "
                        "(ou preencha APLIS_USUARIO e APLIS_SENHA no .env e reinicie o robô).")


def _em_conferencia(ex: Execucao) -> None:
    if ex.status != StatusExecucao.conferencia:
        raise HTTPException(status.HTTP_409_CONFLICT, "A lista só pode ser alterada antes de iniciar.")


@router.post("/listas", response_model=ExecucaoDetalhe, status_code=201)
async def enviar_lista(arquivo: UploadFile = File(...), u: Usuario = Depends(usuario_atual),
                       session: Session = Depends(get_session)):
    """Recebe o PDF ou a planilha Excel e cria uma execução em conferência (RF-01, RF-02, RF-04)."""
    conteudo = await arquivo.read()
    cfg = carregar_config()
    try:
        res = ler_lista(arquivo.filename or "", conteudo, cfg.get("digito_ihq", "7"))
    except EntradaInvalida as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    if not res.casos:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            "O arquivo não tem nenhum caso de origem (só números de IHQ).")
    ex = sv.criar_execucao_de_lista(session, u.nome, arquivo.filename or "lista", res, cfg["painel_anticorpos"],
                                    get_settings().robo_modo)
    return sv.execucao_detalhe(session, ex, res.avisos())


@router.post("/execucoes/avulsa", response_model=ExecucaoDetalhe, status_code=201)
def execucao_avulsa(dados: NumeroCaso, u: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    """RF-03: um caso digitado no painel."""
    cfg = carregar_config()
    ex = sv.criar_execucao(session, u.nome, None, [(dados.original, None)], cfg["painel_anticorpos"], get_settings().robo_modo)
    return sv.execucao_detalhe(session, ex)


@router.post("/execucoes/{execucao_id}/casos", response_model=ExecucaoDetalhe)
def adicionar_caso(execucao_id: int, dados: NumeroCaso, _: Usuario = Depends(usuario_atual),
                   session: Session = Depends(get_session)):
    ex = _execucao(session, execucao_id)
    _em_conferencia(ex)
    if any(c.original == dados.original for c in sv.casos_da_execucao(session, ex.id)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"{dados.original} já está na lista.")
    import json
    session.add(Caso(execucao_id=ex.id, original=dados.original, anticorpos=json.dumps(carregar_config()["painel_anticorpos"], ensure_ascii=False)))
    session.commit()
    return sv.execucao_detalhe(session, ex)


@router.delete("/execucoes/{execucao_id}/casos/{caso_id}", response_model=ExecucaoDetalhe)
def remover_caso(execucao_id: int, caso_id: int, _: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    ex = _execucao(session, execucao_id)
    _em_conferencia(ex)
    c = session.get(Caso, caso_id)
    if not c or c.execucao_id != ex.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Caso não encontrado nesta lista.")
    session.delete(c)
    session.commit()
    return sv.execucao_detalhe(session, ex)


@router.post("/execucoes/{execucao_id}/iniciar", response_model=ExecucaoOut)
def iniciar(execucao_id: int, u: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    ex = _execucao(session, execucao_id)
    _em_conferencia(ex)
    if not sv.casos_da_execucao(session, ex.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "A lista está vazia.")
    outra = sv.execucao_ativa(session, exceto=ex.id)
    if outra:  # RNF-04
        raise HTTPException(status.HTTP_409_CONFLICT, f"A execução #{outra.id} ainda está ativa. Aguarde ou cancele.")
    _anexar_login_aplis(ex, u)
    ex.status, ex.inicio, ex.iniciada_por = StatusExecucao.na_fila, agora(), u.nome
    session.add(ex)
    session.commit()
    return sv.execucao_out(session, ex)


@router.post("/execucoes/{execucao_id}/{acao}", response_model=ExecucaoOut)
def comando(execucao_id: int, acao: str, u: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    """RF-24: pausar, retomar ou cancelar. RF-19: reprocessar-erros."""
    ex = _execucao(session, execucao_id)
    if acao == "reprocessar-erros":
        if sv.execucao_ativa(session, exceto=ex.id):
            raise HTTPException(status.HTTP_409_CONFLICT, "Há outra execução ativa.")
        _anexar_login_aplis(ex, u)
        if sv.reprocessar_erros(session, ex) == 0:
            raise HTTPException(status.HTTP_409_CONFLICT, "Esta execução não tem casos com erro.")
        return sv.execucao_out(session, ex)
    tipos = {"pausar": TipoComando.pausar, "retomar": TipoComando.retomar, "cancelar": TipoComando.cancelar}
    if acao not in tipos:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ação desconhecida.")
    if ex.status == StatusExecucao.conferencia and acao == "cancelar":
        ex.status, ex.fim, ex.aplis_credencial = StatusExecucao.cancelada, agora(), None
        session.add(ex)
        session.commit()
        return sv.execucao_out(session, ex)
    if ex.status not in sv.ATIVAS:
        raise HTTPException(status.HTTP_409_CONFLICT, "Esta execução não está ativa.")
    sv.emitir(session, tipos[acao], ex.id, u.nome)
    return sv.execucao_out(session, ex)


@router.get("/execucoes", response_model=list[ExecucaoOut])
def listar(status_: StatusExecucao | None = Query(None, alias="status"), desde: str | None = None, ate: str | None = None,
           caso: str | None = None, limite: int = Query(50, le=200), _: Usuario = Depends(usuario_atual),
           session: Session = Depends(get_session)):
    """RF-22: histórico com filtro por data (AAAA-MM-DD), status e número do caso."""
    from datetime import datetime, timedelta, timezone
    q = select(Execucao)
    if status_:
        q = q.where(Execucao.status == status_)
    if desde:
        q = q.where(Execucao.criada_em >= datetime.fromisoformat(desde).replace(tzinfo=timezone.utc))
    if ate:
        q = q.where(Execucao.criada_em < datetime.fromisoformat(ate).replace(tzinfo=timezone.utc) + timedelta(days=1))
    if caso:
        q = q.where(Execucao.id.in_(select(Caso.execucao_id).where(  # type: ignore[union-attr]
            (Caso.original.contains(caso)) | (Caso.ihq_criada.contains(caso)))))  # type: ignore[union-attr]
    return [sv.execucao_out(session, e) for e in session.exec(q.order_by(Execucao.id.desc()).limit(limite))]  # type: ignore[union-attr]


@router.get("/execucoes/ativa", response_model=ExecucaoDetalhe | None)
def ativa(_: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    ex = sv.execucao_ativa(session)
    return sv.execucao_detalhe(session, ex) if ex else None


@router.get("/execucoes/{execucao_id}", response_model=ExecucaoDetalhe)
def detalhe(execucao_id: int, _: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    return sv.execucao_detalhe(session, _execucao(session, execucao_id))


@router.get("/execucoes/{execucao_id}/relatorio.csv")
def relatorio(execucao_id: int, _: Usuario = Depends(usuario_atual), session: Session = Depends(get_session)):
    """RF-18/RF-26: relatório separando ok, erro e pendentes."""
    ex = _execucao(session, execucao_id)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["caso_origem", "ihq", "situacao", "ultima_etapa", "topografia", "patologista_supervisor", "erro_tipo", "erro"])
    ordem = {StatusCaso.ok: 0, StatusCaso.ja_existente: 1, StatusCaso.pendente: 2, StatusCaso.erro: 3}
    for c in sorted(sv.casos_da_execucao(session, ex.id), key=lambda c: (ordem.get(c.status, 9), c.id)):
        etapa = ETAPAS[c.etapa_atual].nome if 0 <= c.etapa_atual < len(ETAPAS) else ""
        w.writerow([c.original, c.ihq_criada or "", c.status.value, etapa, c.topografia or "",
                    c.patologista_supervisor or "", c.erro_tipo or "", c.erro_msg or ""])
    nome = f"robo-ihq-execucao-{ex.id}.csv"
    return StreamingResponse(iter(["\ufeff" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{nome}"'})
