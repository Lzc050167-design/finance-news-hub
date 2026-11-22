"""Backfill missing article content from original pages and RSS content fields."""

import asyncio
import hashlib
import sys

import feedparser
import httpx
from sqlalchemy import select, update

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
    feed_items: dict[str, str] = {}
    for entry in feed.entries:
        link = entry.get("link", "")
        ext_id = entry.get("id")
        if not ext_id and link:
            ext_id = hashlib.md5(link.encode()).hexdigest()
        if not ext_id:
            continue
        if len(ext_id) > 255:
            ext_id = "sha256:" + hashlib.sha256(ext_id.encode()).hexdigest()

        prepared = ""
        if hasattr(entry, "content") and entry.content:
            prepared = NewsCleaner.prepare_content(entry.content[0].get("value", ""))
        if prepared:
            feed_items[ext_id] = prepared

    async with async_session_factory() as session:
        stmt = select(News).where(
            News.source_id == source.id,
            (News.content == None) | (News.content == ""),
        )
        result = await session.execute(stmt)
        empty_items = result.scalars().all()

        if not empty_items:
            logger.info("No items need content for {}", source.name)
            return stats

        logger.info("Found {} items needing content for {}", len(empty_items), source.name)
        for item in empty_items:
            prepared = ""
            if item.original_url:
                try:
                    fetched = await asyncio.to_thread(fetch_article_content, item.original_url)
                    prepared = NewsCleaner.prepare_content(fetched)
                except Exception:
                    pass
            if not prepared:
                prepared = feed_items.get(item.external_id, "")
            if not prepared:
                stats["skipped"] += 1
                continue
            result = await session.execute(
                update(News)
                .where(News.id == item.id, News.content.is_(None) | (News.content == ""))
                .values(content=prepared)
                .execution_options(synchronize_session=False)
            )
            stats["updated" if result.rowcount == 1 else "skipped"] += 1

        await session.commit()

    logger.info(
        "Backfill complete for {}: fetched={}, updated={}, skipped={}",
        source.name, stats["fetched"], stats["updated"], stats["skipped"],
    )
    return stats


async def main():
    async with async_session_factory() as session:
        stmt = select(Source).where(Source.id >= 11, Source.enabled == True)
        result = await session.execute(stmt)
        sources = result.scalars().all()

    total_stats = {"fetched": 0, "updated": 0, "skipped": 0, "errors": 0}
    for source in sources:
        stats = await backfill_content_for_source(source)
        for key in total_stats:
            total_stats[key] += stats[key]
    logger.info("=== TOTAL: {} ===", total_stats)
    print(f"\nTotal: {total_stats}")


if __name__ == "__main__":
    asyncio.run(main())
