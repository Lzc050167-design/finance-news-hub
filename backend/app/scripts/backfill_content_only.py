"""Content-only backfill: re-fetch content for items without content.

Optimised version with frequent logging and per-item timeout protection.

Run inside the backend container:
    docker exec -d fnh-backend sh -c "cd /app && python -m app.scripts.backfill_content_only > /tmp/backfill_content.log 2>&1"
"""
import asyncio
import signal
import concurrent.futures

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.collectors.content_fetcher import fetch_article_content
from app.core.logging import logger

DB_URL = "mysql+aiomysql://finance_app:FRhpT3GCXwFh41EC1XPI7w@fnh-mysql/finance_news"

CONTENT_DELAY = 0.5   # seconds between content fetches
FETCH_TIMEOUT = 20     # max seconds per fetch (in thread)
MAX_ITEMS = 99999


async def backfill_content(session_factory):
    """Re-fetch content for items that currently have no content."""
    logger.info("=== Starting content backfill ===")

    async with session_factory() as session:
        stmt = text("""
            SELECT n.id, n.original_url, s.name as source
            FROM news n
            JOIN sources s ON n.source_id = s.id
            WHERE (n.content IS NULL OR n.content = '')
            AND n.original_url IS NOT NULL
            AND n.original_url != ''
            ORDER BY n.id
            LIMIT :limit
        """).bindparams(limit=MAX_ITEMS)
        result = await session.execute(stmt)
        rows = result.fetchall()

    total = len(rows)
    logger.info("Found {} items without content", total)
    fetched = 0
    skipped = 0
    loop = asyncio.get_event_loop()
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=3)

    for i, (news_id, url, source) in enumerate(rows):
        # Log every item for the first 20, then every 20
        if i < 20 or (i + 1) % 20 == 0:
            logger.info("[{}/{}] Fetching id={} source={} url={:.80s}",
                        i + 1, total, news_id, source, url)

        try:
            # Run the blocking fetch in a thread with timeout
            future = executor.submit(fetch_article_content, url)
            content = await asyncio.wait_for(
                loop.run_in_executor(None, lambda: future.result(timeout=FETCH_TIMEOUT)),
                timeout=FETCH_TIMEOUT + 5
            )
            if content and len(content) > 50:
                async with session_factory() as session:
                    await session.execute(
                        text("UPDATE news SET content = :content WHERE id = :id"),
                        {"content": content, "id": news_id},
                    )
                    await session.commit()
                fetched += 1
                if i < 20 or (i + 1) % 20 == 0:
                    logger.info("  -> OK, {} chars".format(len(content)))
            else:
                skipped += 1
                if i < 20 or (i + 1) % 20 == 0:
                    logger.info("  -> skipped (no content or too short)")
        except asyncio.TimeoutError:
            skipped += 1
            logger.info("  -> TIMEOUT for id={}", news_id)
        except Exception as exc:
            skipped += 1
            logger.info("  -> ERROR for id={}: {}", news_id, exc)

        if (i + 1) < total:
            await asyncio.sleep(CONTENT_DELAY)

    executor.shutdown(wait=False)
    logger.info("Content backfill complete: {}/{} fetched, {} skipped", fetched, total, skipped)
    return fetched, skipped


async def main():
    engine = create_async_engine(DB_URL, echo=False, pool_size=5, max_overflow=10)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        c_fetched, c_skipped = await backfill_content(session_factory)
        logger.info("Content backfill: {} fetched, {} skipped", c_fetched, c_skipped)

        with open("/tmp/backfill_content_result.txt", "w") as f:
            f.write(f"Content backfill: {c_fetched} fetched, {c_skipped} skipped\n")
        logger.info("Results written to /tmp/backfill_content_result.txt")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
