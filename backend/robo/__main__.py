"""python -m robo  -> inicia o worker."""
import logging
import os

from app.config import carregar_dotenv, get_settings
from app.db import get_engine, preparar_banco

from .worker import Worker, fabrica_padrao

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
carregar_dotenv()
s = get_settings()
preparar_banco(get_engine())
Worker(s, fabrica_padrao(s), forcar_confirmacao=os.environ.get("ROBO_CONFIRMAR", "0") == "1").rodar()
