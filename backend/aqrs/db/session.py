"""Moteur SQLAlchemy et sessions. Active les hypertables TimescaleDB quand l'extension est disponible."""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from ..core.logs import get_logger
from ..core.settings import get_settings
from .models import HYPERTABLES, Base

log = get_logger("db")
_engine: Engine | None = None
_Session: sessionmaker | None = None


def get_engine() -> Engine:
    global _engine, _Session
    if _engine is None:
        url = get_settings().database_url
        kwargs = {"pool_pre_ping": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
        _engine = create_engine(url, **kwargs)
        _Session = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def reset_engine() -> None:
    global _engine, _Session
    if _engine is not None:
        _engine.dispose()
    _engine, _Session = None, None


def init_db() -> dict:
    """Cree les tables manquantes (les migrations Alembic restent la voie officielle en Postgres)."""
    engine = get_engine()
    Base.metadata.create_all(engine)
    info = {"dialect": engine.dialect.name, "timescale": False}
    if engine.dialect.name == "postgresql":
        with engine.begin() as conn:
            try:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                for table, col in HYPERTABLES.items():
                    conn.execute(
                        text(f"SELECT create_hypertable('{table}', '{col}', if_not_exists => TRUE, migrate_data => TRUE, chunk_time_interval => INTERVAL '365 days')")
                    )
                info["timescale"] = True
            except Exception as exc:  # Postgres simple sans Timescale : on continue
                log.warning("TimescaleDB indisponible : %s", exc)
    return info


@contextmanager
def session_scope() -> Iterator[Session]:
    get_engine()
    assert _Session is not None
    session = _Session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
