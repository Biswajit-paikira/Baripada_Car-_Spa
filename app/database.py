"""SQLAlchemy database engine, session factory, and safe schema migration helpers."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Dict, Generator, Tuple

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

logger = logging.getLogger("baripada_car_spa.db")


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _ensure_sqlite_dir(database_url: str) -> None:
    if database_url.startswith("sqlite:///"):
        raw_path = database_url.replace("sqlite:///", "", 1)
        if raw_path != ":memory:":
            Path(raw_path).parent.mkdir(parents=True, exist_ok=True)


settings = get_settings()
_ensure_sqlite_dir(settings.database_url)

is_sqlite = settings.database_url.startswith("sqlite")
connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}
pool_kwargs = {} if is_sqlite else {"pool_size": 5, "max_overflow": 5, "pool_recycle": 240}

engine = create_engine(
    settings.database_url,
    connect_args=connect_args,
    future=True,
    pool_pre_ping=True,
    **pool_kwargs,
)


if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=15000")
        cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, class_=Session)


# Non-destructive additive column migrations for existing deployments.
_ADDITIVE_COLUMNS: Dict[str, Tuple[Tuple[str, str], ...]] = {
    "administrators": (
        ("session_version", "INTEGER NOT NULL DEFAULT 1"),
    ),
    "business_settings": (
        ("pin_code", "VARCHAR(12) NOT NULL DEFAULT '757002'"),
    ),
    "services": (
        ("promo_enabled", "BOOLEAN NOT NULL DEFAULT FALSE"),
        ("promo_label", "VARCHAR(80) NOT NULL DEFAULT ''"),
        ("promo_valid_from", "VARCHAR(10)"),
        ("promo_valid_until", "VARCHAR(10)"),
    ),
    "service_prices": (
        ("promo_price", "INTEGER"),
    ),
}


def ensure_schema_ready(target_engine: Engine) -> None:
    """Create missing tables and safely add any new additive columns without data loss."""
    Base.metadata.create_all(bind=target_engine)
    inspector = inspect(target_engine)
    existing_tables = set(inspector.get_table_names())

    with target_engine.begin() as conn:
        for table_name, columns in _ADDITIVE_COLUMNS.items():
            if table_name not in existing_tables:
                continue
            existing_cols = {c["name"] for c in inspector.get_columns(table_name)}
            for col_name, col_ddl in columns:
                if col_name not in existing_cols:
                    logger.info("Applying additive migration: %s.%s", table_name, col_name)
                    conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {col_name} {col_ddl}"))


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a clean database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
