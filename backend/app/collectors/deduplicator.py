from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import NormalizedNewsItem
from app.core.logging import logger
from app.models.news import News


class NewsDeduplicator:
    """Checks whether a news item already exists in the database using
    multiple deduplication strategies applied in order."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def is_duplicate(self, item: NormalizedNewsItem) -> tuple[bool, str]:
        """Check whether *item* is a duplicate of an existing record.

        Checks are performed in the following order and the first match
        wins:

        1. ``source_id`` + ``external_id`` combination
        2. ``original_url`` exact match
        3. ``content_hash`` match

        Args:
            item: The normalized news item to check.

        Returns:
            A tuple of ``(is_duplicate, reason)`` where *reason* is a
            human-readable string describing which check matched, or an
            empty string when the item is not a duplicate.
        """
        if item.source_id and item.external_id:
            stmt = (
                select(News.id)
                .where(News.source_id == item.source_id)
                .where(News.external_id == item.external_id)
                .limit(1)
            )
            result = await self._session.execute(stmt)
            if result.scalar_one_or_none() is not None:
                logger.debug(
                    "Duplicate detected (source_id + external_id): source={}, ext_id={}",
                    item.source_id,
                    item.external_id,
                )
                return True, "duplicate by source_id + external_id"

        if item.original_url:
            stmt = (
                select(News.id)
                .where(News.original_url == item.original_url)
                .limit(1)
            )
            result = await self._session.execute(stmt)
            if result.scalar_one_or_none() is not None:
                logger.debug(
                    "Duplicate detected (original_url): {}", item.original_url
                )
                return True, "duplicate by original_url"

        if item.content_hash:
            stmt = (
                select(News.id)
                .where(News.content_hash == item.content_hash)
                .limit(1)
            )
            result = await self._session.execute(stmt)
            if result.scalar_one_or_none() is not None:
                logger.debug(
                    "Duplicate detected (content_hash): {}", item.content_hash
                )
                return True, "duplicate by content_hash"

        return False, ""
