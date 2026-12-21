from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import event
from sqlmodel import Session, create_engine

from .config import get_settings

_engine = None


def get_engine():
    global _engine
    if _engine is None:
        s = get_settings()
        if s.db_url.startswith("sqlite:///"):
            s.dados_dir.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(s.db_url, connect_args={"check_same_thread": False, "timeout": 30})

        @event.listens_for(_engine, "connect")
        def _pragmas(conn, _):  # noqa: ANN001
            cur = conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA busy_timeout=30000")
            cur.close()
    return _engine


_COLUNAS_NOVAS = {  # bancos criados antes destas colunas (instalação sem Alembic, ex.: PC do João)
    "execucao": {"aplis_usuario": "VARCHAR", "aplis_credencial": "VARCHAR"},
    "usuario": {"origem": "VARCHAR NOT NULL DEFAULT 'local'", "sessao_versao": "INTEGER NOT NULL DEFAULT 0"},
}


def preparar_banco(engine) -> None:  # noqa: ANN001
    from sqlalchemy import inspect, text
    from sqlmodel import SQLModel

    SQLModel.metadata.create_all(engine)
    insp = inspect(engine)
    for tabela, cols in _COLUNAS_NOVAS.items():
        existentes = {c["name"] for c in insp.get_columns(tabela)}
        for nome, tipo in cols.items():
            if nome not in existentes:
                with engine.begin() as con:
                    con.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo}"))


def reset_engine() -> None:
    """Usado nos testes para trocar de banco."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as s:
        yield s
