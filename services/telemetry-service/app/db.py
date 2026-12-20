"""Async SQLAlchemy engine and session helpers for Telemetry Service."""

from collections.abc import AsyncGenerator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for telemetry-service ORM models."""


def _normalize_db_url(database_url: str) -> str:
    """Normalize Neon/Postgres URLs for SQLAlchemy asyncpg compatibility."""
    database_url = database_url.strip().strip('"').strip("'")
    if database_url.startswith("postgres://"):
        database_url = "postgresql+asyncpg://" + database_url[len("postgres://") :]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+asyncpg://" + database_url[len("postgresql://") :]
    if database_url.startswith("postgresql+asyncpg://"):
        parts = urlsplit(database_url)
        query = []
        for k, v in parse_qsl(parts.query, keep_blank_values=True):
            if k == "channel_binding":
                continue
            if k == "sslmode":
                query.append(("ssl", "require" if v in ("require", "verify-full", "verify-ca") else v))
            else:
                query.append((k, v))
        database_url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))
        print(f"DB_CONNECT_TARGET scheme={parts.scheme} host={parts.hostname} port={parts.port}", flush=True)
    return database_url


def _build_engine(database_url: str) -> AsyncEngine:
    database_url = _normalize_db_url(database_url)
    is_sqlite = database_url.startswith("sqlite")
    kwargs: dict = {"echo": False, "future": True}
    if is_sqlite:
        kwargs["execution_options"] = {"schema_translate_map": {"telemetry": None}}
    else:
        kwargs["pool_size"] = 10
        kwargs["max_overflow"] = 10
        kwargs["pool_pre_ping"] = True
    return create_async_engine(database_url, **kwargs)


settings = get_settings()
engine: AsyncEngine = _build_engine(settings.telemetry_db_url)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def init_db(target_engine: AsyncEngine | None = None) -> None:
    """Create schema (on PostgreSQL) and telemetry tables."""
    db_engine = target_engine or engine
    is_sqlite = str(db_engine.url).startswith("sqlite")
    async with db_engine.begin() as conn:
        if not is_sqlite:
            exists = (
                await conn.execute(
                    text("SELECT 1 FROM information_schema.schemata WHERE schema_name = 'telemetry'")
                )
            ).scalar_one_or_none()
            if not exists:
                await conn.execute(text("CREATE SCHEMA IF NOT EXISTS telemetry"))
        await conn.run_sync(Base.metadata.create_all)


async def check_db_health(target_engine: AsyncEngine | None = None) -> bool:
    """Verify database connectivity for readiness checks."""
    db_engine = target_engine or engine
    try:
        async with db_engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding an async database session."""
    async with async_session_factory() as session:
        yield session
