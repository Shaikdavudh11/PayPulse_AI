"""Pytest fixtures for isolated Incident Management Service tests."""

import os
from collections.abc import AsyncGenerator
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ["ENABLE_STREAM_CONSUMER"] = "false"

from app.config import Settings
from app.db import Base, get_db_session
from app.events import IncidentEventCoordinator
from app.main import app
from app.workflows.lifecycle import IncidentWorkflowService


@pytest.fixture
async def test_app(tmp_path) -> AsyncGenerator[tuple[AsyncClient, IncidentWorkflowService], None]:
    db_file = tmp_path / "test_incidents.db"
    test_engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        echo=False,
        future=True,
        execution_options={"schema_translate_map": {"incidents": None}},
    )
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)
    test_settings = Settings(
        incident_db_url=f"sqlite+aiosqlite:///{db_file}",
        enable_stream_consumer=False,
        require_human_approval=True,
    )
    workflow = IncidentWorkflowService(test_settings, session_factory)
    await workflow.start()
    coordinator = IncidentEventCoordinator(test_settings, session_factory, workflow)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.state.workflow = workflow
    app.state.event_coordinator = coordinator
    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, workflow

    await coordinator.close()
    await workflow.close()
    app.dependency_overrides.clear()
    await test_engine.dispose()
