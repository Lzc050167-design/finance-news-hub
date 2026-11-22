import hashlib
from datetime import datetime, timezone
from typing import Optional

import feedparser
import httpx
from bs4 import BeautifulSoup

from app.collectors.base import BaseCollector, NormalizedNewsItem, RawNewsItem
from app.core.logging import logger

MAX_RESPONSE_BYTES = 5 * 1024 * 1024  # 5 MB
REQUEST_TIMEOUT_SECONDS = 30
USER_AGENT = (
    "Mozilla/5.0 (compatible; FinanceNewsHub/1.0; +https://financenewshub.example.com)"
)


class RSSCollector(BaseCollector):
    """Collector that fetches and parses RSS / Atom feeds."""

    async def fetch(self, source) -> list[RawNewsItem]:
        """Fetch raw news items from an RSS/Atom feed.

        Args:
            source: A Source model instance with ``feed_url``.

        Returns:
            List of RawNewsItem instances parsed from the feed.
        """
        feed_url: str = source.feed_url
        logger.info("Fetching RSS feed: {}", feed_url)

        try:
            async with httpx.AsyncClient(
                timeout=REQUEST_TIMEOUT_SECONDS,
                follow_redirects=True,
                headers={"User-Agent": USER_AGENT},
            ) as client:
                response = await client.get(feed_url)
                response.raise_for_status()

                content_length = response.headers.get("content-length")
                if content_length and int(content_length) > MAX_RESPONSE_BYTES:
                    logger.warning(
                        "Feed response too large ({} bytes), skipping: {}",
                        content_length,
                        feed_url,
                    )
                    return []

                body = response.content
                if len(body) > MAX_RESPONSE_BYTES:
                    logger.warning(
                        "Feed response body exceeds {} bytes, truncating: {}",
                        MAX_RESPONSE_BYTES,
                        feed_url,
                    )
                    body = body[:MAX_RESPONSE_BYTES]

        except httpx.TimeoutException:
            logger.error("Timeout fetching feed: {}", feed_url)
            return []
        except httpx.HTTPStatusError as exc:
            logger.error(
                "HTTP {} while fetching feed: {}", exc.response.status_code, feed_url
            )
            return []
        except httpx.RequestError as exc:
            logger.error("Request error fetching feed {}: {}", feed_url, exc)
            return []

        feed = feedparser.parse(body)

        if feed.bozo and not feed.entries:
            logger.warning(
                "Feed parse error (bozo) for {}: {}",
                feed_url,
                getattr(feed, "bozo_exception", "unknown"),
            )
            return []

        items: list[RawNewsItem] = []
        for entry in feed.entries:
            try:
                item = self._entry_to_raw_item(entry, source)
                items.append(item)
            except Exception as exc:
                logger.warning(
                    "Failed to parse feed entry from {}: {}", feed_url, exc
                )

        logger.info("Fetched {} items from {}", len(items), feed_url)
        return items

    async def parse(self, raw_item: RawNewsItem) -> NormalizedNewsItem:
        """Parse and normalize a raw news item from an RSS feed.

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

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _entry_to_raw_item(entry, source) -> RawNewsItem:
        """Convert a single feedparser entry into a RawNewsItem."""
        link = entry.get("link", "")

        external_id = entry.get("id")
        if not external_id and link:
            external_id = hashlib.md5(link.encode()).hexdigest()

        published_at = RSSCollector._parse_published_date(entry)

        image_url = RSSCollector._extract_image(entry)

        summary = entry.get("summary", "")
        content = ""
        if hasattr(entry, "content") and entry.content:
            content = entry.content[0].get("value", "")

        return RawNewsItem(
            external_id=external_id,
            title=entry.get("title"),
            summary=summary,
            content=content,
            original_url=link or None,
            image_url=image_url,
            author=entry.get("author"),
            published_at=published_at,
            language=entry.get("language", "en"),
            source_id=getattr(source, "id", None),
            extra={
                "tags": [t.get("term", "") for t in entry.get("tags", [])],
                "feed_title": entry.get("feed", {}).get("title", ""),
            },
        )

    @staticmethod
    def _parse_published_date(entry) -> Optional[datetime]:
        """Extract and convert the published date to a UTC datetime."""
        published_parsed = entry.get("published_parsed")
        if published_parsed is None:
            published_parsed = entry.get("updated_parsed")
        if published_parsed is None:
            return None

        try:
            from calendar import timegm

            timestamp = timegm(published_parsed)
            return datetime.fromtimestamp(timestamp, tz=timezone.utc)
        except (OverflowError, ValueError, OSError) as exc:
            logger.debug("Could not parse published date: {}", exc)
            return None

    @staticmethod
    def _extract_image(entry) -> Optional[str]:
        """Extract the first available image URL from a feed entry."""
        media_content = entry.get("media_content")
        if media_content:
            for media in media_content:
                url = media.get("url")
                if url:
                    return url

        media_thumbnail = entry.get("media_thumbnail")
        if media_thumbnail:
            for thumb in media_thumbnail:
                url = thumb.get("url")
                if url:
                    return url

        enclosures = entry.get("enclosures", [])
        for enclosure in enclosures:
            enc_type = enclosure.get("type", "")
            if enc_type.startswith("image/"):
                return enclosure.get("href") or enclosure.get("url")

        return None
