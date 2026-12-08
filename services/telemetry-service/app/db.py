"""Async SQLAlchemy engine and session helpers for Telemetry Service."""

from collections.abc import AsyncGenerator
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


def _build_engine(database_url: str) -> AsyncEngine:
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
