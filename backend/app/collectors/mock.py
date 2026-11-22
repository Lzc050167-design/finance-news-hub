import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from app.collectors.base import BaseCollector, NormalizedNewsItem, RawNewsItem
from app.core.logging import logger

FIXTURE_PATH = Path(__file__).resolve().parent.parent.parent / "tests" / "fixtures" / "mock_news.json"


class MockCollector(BaseCollector):
    """Collector that reads from a local JSON fixture file.

    Used for local development and testing when external feeds are not
    available.
    """

    def __init__(self, fixture_path: Optional[Path] = None) -> None:
        self._fixture_path = fixture_path or FIXTURE_PATH

    async def fetch(self, source) -> list[RawNewsItem]:
        """Load raw news items from the JSON fixture file.

        Args:
            source: A Source model instance (used only for ``source.id``).

        Returns:
            List of RawNewsItem instances from the fixture.
        """
        logger.info("Loading mock news from {}", self._fixture_path)

        if not self._fixture_path.exists():
            logger.error("Mock fixture not found: {}", self._fixture_path)
            return []

        try:
            data = json.loads(self._fixture_path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Failed to read mock fixture {}: {}", self._fixture_path, exc)
            return []

        items: list[RawNewsItem] = []
        for entry in data:
            published_at = self._parse_date(entry.get("published_at"))
            items.append(
                RawNewsItem(
                    external_id=entry.get("external_id"),
                    title=entry.get("title"),
                    summary=entry.get("summary"),
                    content=entry.get("content"),
                    original_url=entry.get("original_url"),
                    image_url=entry.get("image_url"),
                    author=entry.get("author"),
                    published_at=published_at,
                    language=entry.get("language", "en"),
                    source_id=getattr(source, "id", None),
                    extra=entry.get("extra", {}),
                )
            )

        logger.info("Loaded {} mock items from {}", len(items), self._fixture_path)
        return items

    async def parse(self, raw_item: RawNewsItem) -> NormalizedNewsItem:
        """Normalize a raw mock item into a NormalizedNewsItem.

        Args:
            raw_item: A RawNewsItem produced by :meth:`fetch`.

        Returns:
            A NormalizedNewsItem ready for downstream processing.
        """
        return NormalizedNewsItem(
            external_id=raw_item.external_id,
            title=raw_item.title or "",
            summary=raw_item.summary,
            content=raw_item.content,
            original_url=raw_item.original_url,
            image_url=raw_item.image_url,
            author=raw_item.author,
            published_at=raw_item.published_at,
            language=raw_item.language,
            source_id=raw_item.source_id,
        )

    @staticmethod
    def _parse_date(value) -> Optional[datetime]:
        """Parse an ISO-8601 date string into a UTC datetime."""
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        try:
            dt = datetime.fromisoformat(value)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt
        except (ValueError, TypeError):
            logger.debug("Could not parse date: {}", value)
            return None
