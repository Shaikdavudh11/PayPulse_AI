"""Pytest fixtures for isolated AI Engine tests."""

import os
from collections.abc import AsyncGenerator
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ["ENABLE_STREAM_CONSUMER"] = "false"
os.environ["INCIDENT_TRIGGER_ENABLED"] = "false"
os.environ["LLM_PROVIDER"] = "none"

from app.config import Settings
from app.db import Base, get_db_session
from app.events import AIPipelineCoordinator
from app.main import app


@pytest.fixture
async def test_app(tmp_path) -> AsyncGenerator[tuple[AsyncClient, AIPipelineCoordinator], None]:
    db_file = tmp_path / "test_ai_engine.db"
    test_engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        echo=False,
        future=True,
        execution_options={"schema_translate_map": {"ai_engine": None}},
    )
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    test_settings = Settings(
        ai_db_url=f"sqlite+aiosqlite:///{db_file}",
        enable_stream_consumer=False,
        incident_trigger_enabled=False,
        llm_provider="none",
    )
    coordinator = AIPipelineCoordinator(test_settings, session_factory)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.state.coordinator = coordinator
    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, coordinator

    await coordinator.close()
    app.dependency_overrides.clear()
    await test_engine.dispose()
