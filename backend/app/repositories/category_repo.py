from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models.category import Category


class CategoryRepository:
    """Repository for category operations."""

    @classmethod
    async def get_all(cls, session: AsyncSession) -> list[Category]:
        """Get all categories ordered by name."""
        query = select(Category).order_by(Category.name)
        result = await session.execute(query)
        categories = list(result.scalars().all())
        logger.debug(f"Fetched {len(categories)} categories")
        return categories
