"""API do robô de IHQ. Rotas em /api/v1."""
import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse
from sqlmodel import Session

from .auth import exigir_admin, garantir_admin_inicial
from .config import carregar_dotenv, get_settings
from .db import get_engine, preparar_banco
from .routers import auth, casos, execucoes, sistema

log = logging.getLogger("robo_ihq.api")
carregar_dotenv()  # rodando sem Docker: lê o .env da raiz


@asynccontextmanager
async def ciclo(app: FastAPI):
    s = get_settings()
    s.dados_dir.mkdir(parents=True, exist_ok=True)
    s.capturas_dir.mkdir(parents=True, exist_ok=True)
    engine = get_engine()
    preparar_banco(engine)  # no Docker o Alembic roda antes; aqui garante testes, dev e bancos antigos
    with Session(engine) as session:
        garantir_admin_inicial(session)
    if s.robo_modo != "simulacao":
        log.warning("ROBO_MODO=%s: o worker vai operar o apLIS, sempre pedindo confirmação antes de gravar.", s.robo_modo)
    yield


def criar_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Robô IHQ", version="1.2.0", lifespan=ciclo, docs_url=None, redoc_url=None,
                  openapi_url="/api/v1/openapi.json")
    origens = [o for o in s.cors_origins if o != "*"]  # com cookie, "*" não é permitido
    app.add_middleware(CORSMiddleware, allow_origins=origens, allow_credentials=True,
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"])
    for r in (auth.router, execucoes.router, casos.router, sistema.router):
        app.include_router(r, prefix="/api/v1")

    @app.get("/api/v1/docs", include_in_schema=False)
    def docs(_=Depends(exigir_admin)):
        return get_swagger_ui_html(openapi_url="/api/v1/openapi.json", title="Robô IHQ - API")

    @app.exception_handler(Exception)
    async def erro_geral(_req, exc: Exception):
        log.exception("Erro não tratado")
        return JSONResponse({"detail": "Erro interno. Veja o log do servidor."}, status_code=500)

    return app


app = criar_app()
