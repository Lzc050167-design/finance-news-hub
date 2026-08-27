"""Re-fetch content for Chinese source items using the improved content fetcher.

Run inside the backend container:
    docker exec -d fnh-backend sh -c "cd /app && python -m app.scripts.backfill_chinese_content > /tmp/backfill_cn.log 2>&1"
"""
import asyncio
import concurrent.futures
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.collectors.content_fetcher import fetch_article_content
from app.core.logging import logger

DB_URL = "mysql+aiomysql://finance_app:FRhpT3GCXwFh41EC1XPI7w@fnh-mysql/finance_news"

FETCH_TIMEOUT = 20
CONTENT_DELAY = 0.3
MAX_ITEMS = 99999


async def main():
    engine = create_async_engine(DB_URL, echo=False, pool_size=5, max_overflow=10)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    # Find items from Chinese sources (id >= 11) that need content
    async with session_factory() as session:
        stmt = text("""
            SELECT n.id, n.original_url, s.name as source, LENGTH(n.content) as content_len
            FROM news n
            JOIN sources s ON n.source_id = s.id
            WHERE n.source_id >= 11
            AND n.original_url IS NOT NULL
            AND n.original_url != ''
            AND (n.content IS NULL OR n.content = '' OR LENGTH(n.content) < 200)
            ORDER BY n.id DESC
            LIMIT :limit
        """).bindparams(limit=MAX_ITEMS)
        result = await session.execute(stmt)
        rows = result.fetchall()

    total = len(rows)
    logger.info("Found {} items to re-fetch content", total)

    fetched = 0
    skipped = 0
    loop = asyncio.get_event_loop()
    executor = concurrent.futures.ThreadPoolExecutor(max_workers=3)

    for i, (news_id, url, source, content_len) in enumerate(rows):
        try:
            future = loop.run_in_executor(executor, fetch_article_content, url)
            content = await asyncio.wait_for(future, timeout=FETCH_TIMEOUT)
            if content and len(content) > 100:
                async with session_factory() as session:
                    await session.execute(
                        text("UPDATE news SET content = :content WHERE id = :id"),
                        {"content": content, "id": news_id},
                    )
                    await session.commit()
                fetched += 1
                logger.debug("Fetched content for id={} ({}) - {} chars", news_id, source, len(content))
            else:
                skipped += 1
        except asyncio.TimeoutError:
            skipped += 1
            logger.debug("Timeout fetching content for id={}", news_id)
        except Exception as exc:
            skipped += 1
            logger.debug("Content fetch failed for id={}: {}", news_id, exc)

        if (i + 1) <= 20 or (i + 1) % 20 == 0 or (i + 1) == total:
            logger.info("Progress: {}/{} ({} fetched, {} skipped)", i + 1, total, fetched, skipped)

        if (i + 1) < total:
            await asyncio.sleep(CONTENT_DELAY)

    executor.shutdown(wait=False)
    logger.info("Content re-fetch complete: {}/{} fetched, {} skipped", fetched, total, skipped)

    with open("/tmp/backfill_cn_result.txt", "w") as f:
        f.write(f"Content re-fetch: {fetched} fetched, {skipped} skipped out of {total}\n")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
