from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# Configure deterministic test environment before importing app
os.environ.setdefault("APP_ENV", "test")
os.environ.setdefault("PAYMENT_WEBHOOK_SECRET", "whsec_test_secret_tomato_live")
os.environ.setdefault("EVAL_MODE", "true")
os.environ.setdefault("DISPATCH_WORKER_INLINE_FALLBACK", "false")
os.environ.setdefault("JWT_SECRET_KEY", "test-jwt-access-secret-key-at-least-32-chars")
os.environ.setdefault("JWT_REFRESH_SECRET_KEY", "test-jwt-refresh-secret-key-at-least-32-chars")

from app.core.database import Base, get_db
from app.main import app


TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///:memory:")


@pytest_asyncio.fixture()
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(TEST_DB_URL, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with session_maker() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture()
async def client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    # Stub Redis rate limit & pubsub calls only when real Redis isn't running
    with (
        patch("app.core.deps.check_rate_limit", new=AsyncMock(return_value=(True, 100))),
        patch("app.services.order_state_machine.publish_event", new=AsyncMock()),
        patch("app.services.payment_service.publish_event", new=AsyncMock()),
        patch("app.services.notification_service.publish_event", new=AsyncMock()),
        patch("app.services.dispatch_service.publish_event", new=AsyncMock()),
        patch("app.services.location_service.publish_event", new=AsyncMock()),
        patch("app.services.location_service.update_rider_geo", new=AsyncMock(return_value=True)),
        patch("app.services.dispatch_service.sync_rider_capacity_redis", new=AsyncMock()),
        patch("app.services.order_state_machine.sync_rider_capacity_redis", new=AsyncMock()),
        patch("app.api.orders.enqueue_dispatch_job", new=AsyncMock()),
        patch("app.api.eval.update_rider_geo", new=AsyncMock(return_value=True)),
        patch("app.realtime.ws_manager.ws_manager.start", new=AsyncMock()),
        patch("app.realtime.ws_manager.ws_manager.stop", new=AsyncMock()),
    ):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac

    app.dependency_overrides.clear()
