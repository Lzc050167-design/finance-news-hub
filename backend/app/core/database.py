from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

engine = create_async_engine(
    settings.database_url,
    echo=settings.APP_ENV == "development",
    pool_pre_ping=True,
    # Pool tuning — each gunicorn worker (×4) + scheduler (×1) has its own pool.
    # Total baseline: 5 processes × 10 = 50 connections (MySQL default max=151).
    pool_size=10,
    max_overflow=5,
    # Recycle connections every hour to avoid MySQL stale-connection drops.
    pool_recycle=3600,
    # Wait up to 30s for a connection from the pool before raising.
    pool_timeout=30,
)

async_session_factory = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


def escape_like(value: str) -> str:
    """Escape special LIKE/ILIKE wildcard characters in user input."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
