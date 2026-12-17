"""python -m robo  -> inicia o worker."""
import logging
import os

from sqlmodel import SQLModel

from app.config import get_settings
from app.db import get_engine

from .worker import Worker, fabrica_padrao

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
s = get_settings()
SQLModel.metadata.create_all(get_engine())
Worker(s, fabrica_padrao(s), confirmar_gravacoes=os.environ.get("ROBO_CONFIRMAR", "1") == "1").rodar()
