"""Engine / session factory, built lazily from DATABASE_URL."""

from __future__ import annotations

import os
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

DEFAULT_DATABASE_URL = "postgresql+psycopg://vybd:vybd@localhost:5433/vybd"


def database_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)
    # Neon / Vercel hand out postgres:// or postgresql:// URLs; we use the psycopg 3 driver.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


def serverless() -> bool:
    return bool(os.environ.get("VERCEL"))


@lru_cache(maxsize=1)
def engine() -> Engine:
    if serverless():
        # One short-lived instance per request burst: no pool, Neon's pooler does the pooling.
        return create_engine(
            database_url(), poolclass=NullPool,
            connect_args={"connect_timeout": 10, "prepare_threshold": None},
        )
    return create_engine(
        database_url(), pool_pre_ping=True, connect_args={"connect_timeout": 3}
    )


@lru_cache(maxsize=1)
def session_factory() -> sessionmaker[Session]:
    return sessionmaker(bind=engine(), expire_on_commit=False)


def db_ok() -> bool:
    try:
        with engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
