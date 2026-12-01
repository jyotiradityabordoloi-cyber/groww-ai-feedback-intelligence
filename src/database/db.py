"""SQLite engine and session management."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from src.database.models import Base

_engines: dict[str, Engine] = {}
_factories: dict[str, sessionmaker] = {}


def _resolve(database_url: str | None) -> str:
    if database_url is None:
        from config.settings import get_settings

        database_url = get_settings().database_url
    return database_url


def get_engine(database_url: str | None = None) -> Engine:
    database_url = _resolve(database_url)
    if database_url not in _engines:
        engine = create_engine(database_url, future=True, connect_args={"check_same_thread": False})

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

        Base.metadata.create_all(engine)
        _engines[database_url] = engine
        _factories[database_url] = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    return _engines[database_url]


def init_db(database_url: str | None = None) -> Engine:
    return get_engine(database_url)


@contextmanager
def session_scope(database_url: str | None = None) -> Iterator[Session]:
    database_url = _resolve(database_url)
    get_engine(database_url)
    session = _factories[database_url]()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
