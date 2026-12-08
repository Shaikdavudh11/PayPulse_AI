"""Pytest fixtures for isolated Telemetry Service tests."""

import os
from collections.abc import AsyncGenerator
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ["ENABLE_STREAM_CONSUMER"] = "false"
os.environ["AI_TRIGGER_ENABLED"] = "false"

from app.config import Settings
from app.db import Base, get_db_session
from app.main import app
from app.processors.normalizer import TelemetryProcessor


@pytest.fixture
async def test_app(tmp_path) -> AsyncGenerator[tuple[AsyncClient, TelemetryProcessor], None]:
    db_file = tmp_path / "test_telemetry.db"
    test_engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        echo=False,
        future=True,
        execution_options={"schema_translate_map": {"telemetry": None}},
    )
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    test_settings = Settings(
        telemetry_db_url=f"sqlite+aiosqlite:///{db_file}",
        enable_stream_consumer=False,
        ai_trigger_enabled=False,
    )
    processor = TelemetryProcessor(test_settings, session_factory)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.state.processor = processor
    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, processor

    await processor.close()
    app.dependency_overrides.clear()
    await test_engine.dispose()
