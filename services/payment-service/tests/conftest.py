"""Pytest fixtures for isolated Payment Service tests."""

import os
from collections.abc import AsyncGenerator
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

os.environ["PAYMENT_TELEMETRY_ENABLED"] = "false"
os.environ["AUTO_START_SIMULATOR"] = "false"

from app.config import Settings
from app.db import Base, get_db_session
from app.events import PaymentEventPublisher
from app.main import app
from app.simulator.engine import PaymentSimulator


@pytest.fixture
async def test_app(tmp_path) -> AsyncGenerator[tuple[AsyncClient, PaymentSimulator], None]:
    """Spin up isolated SQLite DB + PaymentSimulator per test."""
    db_file = tmp_path / "test_payments.db"
    test_engine = create_async_engine(
        f"sqlite+aiosqlite:///{db_file}",
        echo=False,
        future=True,
        execution_options={"schema_translate_map": {"payments": None}},
    )
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(test_engine, expire_on_commit=False, class_=AsyncSession)

    test_settings = Settings(
        payment_db_url=f"sqlite+aiosqlite:///{db_file}",
        payment_telemetry_enabled=False,
        payment_simulator_seed=42,
        auto_start_simulator=False,
    )
    publisher = PaymentEventPublisher(test_settings)
    simulator = PaymentSimulator(test_settings, session_factory, publisher)
    await simulator.initialize()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    app.state.publisher = publisher
    app.state.simulator = simulator
    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, simulator

    await simulator.stop()
    await publisher.close()
    app.dependency_overrides.clear()
    await test_engine.dispose()
