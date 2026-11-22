from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
from abc import ABC, abstractmethod


@dataclass
class RawNewsItem:
    """Raw news item from a collector before processing."""
    external_id: Optional[str] = None
    title: Optional[str] = None
    summary: Optional[str] = None
    content: Optional[str] = None
    original_url: Optional[str] = None
    image_url: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    language: str = "en"
    source_id: Optional[int] = None
    extra: dict = field(default_factory=dict)


@dataclass
class NormalizedNewsItem:
    """Cleaned and normalized news item ready for database insertion."""
    external_id: Optional[str] = None
    title: str = ""
    summary: Optional[str] = None
    content: Optional[str] = None
    original_url: Optional[str] = None
    image_url: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    language: str = "en"
    source_id: Optional[int] = None
    category_slug: Optional[str] = None
    content_hash: Optional[str] = None


class BaseCollector(ABC):
    """Base class for all news collectors."""

    @abstractmethod
    async def fetch(self, source) -> list[RawNewsItem]:
        """Fetch raw news items from a source.

        Args:
            source: A Source model instance with feed_url, base_url, etc.

        Returns:
            List of RawNewsItem instances.
        """
        ...

    @abstractmethod
    async def parse(self, raw_item: RawNewsItem) -> NormalizedNewsItem:
        """Parse and normalize a raw news item.

        Args:
            raw_item: A RawNewsItem from fetch().

        Returns:
            A NormalizedNewsItem ready for database insertion.
        """
        ...
