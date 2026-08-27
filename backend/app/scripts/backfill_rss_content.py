"""Backfill content for existing news items using RSS feed descriptions.

Re-fetches each RSS source, matches items by external_id, and updates
the ``content`` column when it is currently empty.  Uses the raw RSS
summary/description HTML (which RSSHub provides with rich formatting)
as the article body.
"""

import asyncio
import sys
from datetime import datetime, timezone

import feedparser
import httpx
from sqlalchemy import select, update

# -- bootstrap path so we can import app modules -----------------------
sys.path.insert(0, "/opt/finance-news-hub/backend")

from app.collectors.cleaner import NewsCleaner
from app.collectors.content_fetcher import fetch_article_content
from app.core.database import async_session_factory
from app.core.logging import logger
from app.models.news import News
from app.models.source import Source


REQUEST_TIMEOUT = 30
USER_AGENT = (
    "Mozilla/5.0 (compatible; FinanceNewsHub/1.0; +https://zcliu.click)"
)


async def backfill_content_for_source(source) -> dict:
    """Re-fetch a single RSS source and fill in missing content."""
    stats = {"fetched": 0, "updated": 0, "skipped": 0, "errors": 0}

    logger.info("Backfill: fetching feed {} ({})", source.name, source.feed_url)

    try:
        async with httpx.AsyncClient(
            timeout=REQUEST_TIMEOUT,
            follow_redirects=True,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            resp = await client.get(source.feed_url)
            resp.raise_for_status()
            body = resp.content
    except Exception as exc:
        logger.error("Failed to fetch feed for {}: {}", source.name, exc)
        stats["errors"] += 1
        return stats

    feed = feedparser.parse(body)
    if feed.bozo and not feed.entries:
        logger.warning("Feed parse error for {}", source.name)
        stats["errors"] += 1
        return stats

    stats["fetched"] = len(feed.entries)

    # Build a map of external_id -> raw summary HTML from the feed
    feed_items: dict[str, str] = {}
    for entry in feed.entries:
        link = entry.get("link", "")
        ext_id = entry.get("id")
        if not ext_id and link:
            import hashlib
            ext_id = hashlib.md5(link.encode()).hexdigest()
        if not ext_id:
            continue

        # Prefer content, then summary/description
        raw_html = ""
        if hasattr(entry, "content") and entry.content:
            raw_html = entry.content[0].get("value", "")
        if not raw_html:
            raw_html = entry.get("summary", "")
        if raw_html:
            feed_items[ext_id] = raw_html

    if not feed_items:
        logger.info("No feed items with content for {}", source.name)
        return stats

    # Query DB for news items from this source that have empty content
    async with async_session_factory() as session:
        stmt = select(News).where(
            News.source_id == source.id,
            (News.content == None) | (News.content == ""),  # noqa: E711
        )
        result = await session.execute(stmt)
        empty_items = result.scalars().all()

        if not empty_items:
            logger.info("No items need content for {}", source.name)
            return stats

        logger.info(
            "Found {} items needing content for {}",
            len(empty_items),
            source.name,
        )

        for item in empty_items:
            raw_html = feed_items.get(item.external_id, "")

            # Try fetching from original URL first
            if item.original_url:
                try:
                    fetched = await asyncio.to_thread(
                        fetch_article_content, item.original_url
                    )
                    if fetched:
                        item.content = NewsCleaner.sanitize_content(fetched)
                        stats["updated"] += 1
                        logger.debug("Fetched article content for: {}", item.title)
                        continue
                except Exception:
                    pass

            # Fallback: use RSS summary HTML
            if raw_html:
                sanitized = NewsCleaner.sanitize_content(raw_html)
                if sanitized and len(sanitized) > 50:
                    item.content = sanitized
                    stats["updated"] += 1
                    logger.debug("Used RSS summary as content for: {}", item.title)
                    continue

            stats["skipped"] += 1

        await session.commit()

    logger.info(
        "Backfill complete for {}: fetched={}, updated={}, skipped={}",
        source.name,
        stats["fetched"],
        stats["updated"],
        stats["skipped"],
    )
    return stats


async def main():
    async with async_session_factory() as session:
        # Process sources 11-18 (Chinese sources) that need backfill
        stmt = select(Source).where(Source.id >= 11, Source.enabled == True)  # noqa: E712
        result = await session.execute(stmt)
        sources = result.scalars().all()

    total_stats = {"fetched": 0, "updated": 0, "skipped": 0, "errors": 0}

    for source in sources:
        stats = await backfill_content_for_source(source)
        for k in total_stats:
            total_stats[k] += stats[k]

    logger.info("=== TOTAL: {} ===", total_stats)
    print(f"\nTotal: {total_stats}")


if __name__ == "__main__":
    asyncio.run(main())
