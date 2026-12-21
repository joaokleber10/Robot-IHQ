import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture(autouse=True)
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setenv("DADOS_DIR", str(tmp_path / "dados"))
    monkeypatch.setenv("LOGS_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("PERFIL_DIR", str(tmp_path / "perfil"))
    monkeypatch.delenv("CONFIG_PATH", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SESSION_SECRET", "x" * 40)
    monkeypatch.setenv("ADMIN_USUARIO", "admin")
    monkeypatch.setenv("ADMIN_SENHA_INICIAL", "senha-de-teste-123")
    monkeypatch.setenv("ROBO_MODO", "simulacao")
    monkeypatch.setenv("CORS_ORIGINS", "http://painel.lab:8080")
    monkeypatch.delenv("ADMINS_APLIS", raising=False)
    from app import db, limite_login
    limite_login.limpar()
    db.reset_engine()
    from sqlmodel import SQLModel
    import app.models  # noqa: F401  (registra as tabelas)
    SQLModel.metadata.create_all(db.get_engine())
    yield tmp_path
    db.reset_engine()


@pytest.fixture
def cliente():
    from fastapi.testclient import TestClient
    from app.main import criar_app
    with TestClient(criar_app()) as c:
        yield c


@pytest.fixture
def logado(cliente):
    r = cliente.post("/api/v1/auth/login", json={"usuario": "admin", "senha": "senha-de-teste-123"})
    assert r.status_code == 200, r.text
    return cliente
