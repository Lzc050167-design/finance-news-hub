"""Shared test fixtures — async SQLite DB, test client, auth helpers."""

import asyncio
import os
import tempfile
from typing import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base, get_db
from app.main import app

# Use a temp file-based SQLite for tests (avoids in-memory connection sharing issues)
_test_db_directory = tempfile.TemporaryDirectory(prefix="fnh-tests-")
_test_db_file = os.path.join(_test_db_directory.name, "fnh_test.db")
TEST_DB_URL = f"sqlite+aiosqlite:///{_test_db_file}"

engine = create_async_engine(TEST_DB_URL, echo=False)
TestSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)


async def _drop_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(autouse=True)
async def setup_db(monkeypatch):
    """Create fresh tables before each test, drop after."""
    from app.core import cache, rate_limit
    from unittest.mock import AsyncMock

    # Never connect tests to a developer's Redis. Keep limits enabled, but
    # give each test independent counters just like its independent database.
    monkeypatch.setattr(cache, "get_redis", AsyncMock(return_value=None))
    monkeypatch.setattr(rate_limit, "get_redis", AsyncMock(return_value=None))
    for limiter in (rate_limit.signup_limiter, rate_limit.agent_limiter, rate_limit.translate_limiter):
        limiter._mem_buckets.clear()
        limiter._mem_lock = asyncio.Lock()
    rate_limit.login_limiter._mem_failures.clear()
    rate_limit.login_limiter._mem_locked.clear()
    rate_limit.login_limiter._mem_lock = asyncio.Lock()
    await _create_tables()
    yield
    await _drop_tables()
    await engine.dispose()  # Release SQLite handles before TemporaryDirectory cleanup on Windows.


async def _override_get_db() -> AsyncGenerator[AsyncSession, None]:
    async with TestSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


app.dependency_overrides[get_db] = _override_get_db


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a test DB session for direct data setup."""
    async with TestSessionLocal() as session:
        yield session
        await session.commit()


@pytest_asyncio.fixture
async def client() -> AsyncGenerator[AsyncClient, None]:
    """Provide an async HTTP test client."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


# ---------- Auth helpers ----------

async def register_and_login(client: AsyncClient, username: str = "testuser",
                             email: str = "test@example.com", password: str = "testpass123") -> str:
    """Register a user and return the JWT token."""
    await client.post("/api/v1/auth/register", json={
        "username": username,
        "email": email,
        "password": password,
    })
    resp = await client.post("/api/v1/auth/login", json={
        "username": username,
        "password": password,
    })
    return resp.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def create_admin(client: AsyncClient) -> str:
    """Create an admin user directly and return token."""
    from app.core.security import hash_password, create_access_token
    async with TestSessionLocal() as session:
        from app.models.user import User
        admin = User(
            username="admin",
            email="admin@test.com",
            password_hash=hash_password("adminpass"),
            role="admin",
            is_active=True,
        )
        session.add(admin)
        await session.commit()
        await session.refresh(admin)
        token = create_access_token({"sub": admin.id, "role": "admin"})
        return token

