from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models.source import Source
from app.schemas.source import SourceCreate, SourceUpdate


class SourceRepository:
    """Repository for source operations."""

    @classmethod
    async def get_all(cls, session: AsyncSession) -> list[Source]:
        """Get all sources ordered by name."""
        query = select(Source).order_by(Source.name)
        result = await session.execute(query)
        sources = list(result.scalars().all())
        logger.debug(f"Fetched {len(sources)} sources")
        return sources

    @classmethod
    async def get_by_id(
        cls, session: AsyncSession, source_id: int
    ) -> Optional[Source]:
        """Get a single source by ID."""
        query = select(Source).where(Source.id == source_id)
        result = await session.execute(query)
        return result.scalar_one_or_none()

    @classmethod
    async def create(cls, session: AsyncSession, data: SourceCreate) -> Source:
        """Create a new source."""
        source = Source(**data.model_dump())
        session.add(source)
        await session.flush()
        await session.refresh(source)
        logger.info(f"Created source: {source.name} (id={source.id})")
        return source

    @classmethod
    async def update(
        cls, session: AsyncSession, source: Source, data: SourceUpdate
    ) -> Source:
        """Update an existing source with provided fields."""
        update_data = data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(source, field, value)
        await session.flush()
        await session.refresh(source)
        logger.info(f"Updated source: {source.name} (id={source.id})")
        return source

    @classmethod
    async def get_enabled(cls, session: AsyncSession) -> list[Source]:
        """Get only enabled sources ordered by name."""
        query = (
            select(Source)
            .where(Source.enabled.is_(True))
            .order_by(Source.name)
        )
        result = await session.execute(query)
        sources = list(result.scalars().all())
        logger.debug(f"Fetched {len(sources)} enabled sources")
        return sources
