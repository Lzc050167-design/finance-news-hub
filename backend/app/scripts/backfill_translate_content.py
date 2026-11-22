"""Backfill script: translate existing titles to Chinese and re-fetch content for items without content.

Run inside the backend container:
    docker exec -d fnh-backend sh -c "python -m app.scripts.backfill_translate_content > /tmp/backfill_tc.log 2>&1"
"""
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from app.collectors.content_fetcher import fetch_article_content
from app.services.translator import translate_titles_batch
from app.core.logging import logger

# Use the production DB URL
DB_URL = "mysql+aiomysql://finance_app:FRhpT3GCXwFh41EC1XPI7w@fnh-mysql/finance_news"

TITLE_BATCH = 10          # titles per LLM call
LLM_DELAY = 1.0           # seconds between batch LLM calls
CONTENT_DELAY = 0.5       # seconds between content fetches
MAX_ITEMS = 99999


async def backfill_titles(session_factory):
    """Translate all non-Chinese titles to Chinese using batched LLM calls."""
    logger.info("=== Starting title translation backfill ===")

    async with session_factory() as session:
        stmt = text("""
            SELECT id, title FROM news
            WHERE title REGEXP '[A-Za-z]'
            AND title NOT REGEXP '[一-龥]'
            ORDER BY id
            LIMIT :limit
        """).bindparams(limit=MAX_ITEMS)
        result = await session.execute(stmt)
        rows = result.fetchall()

    total = len(rows)
    logger.info("Found {} titles to translate", total)
    translated = 0
    failed = 0

    for batch_start in range(0, total, TITLE_BATCH):
        batch_rows = rows[batch_start:batch_start + TITLE_BATCH]
        batch_ids = [r[0] for r in batch_rows]
        batch_titles = [r[1] for r in batch_rows]

        try:
            new_titles = translate_titles_batch(batch_titles, batch_size=TITLE_BATCH)
            for news_id, old_title, new_title in zip(batch_ids, batch_titles, new_titles):
                if new_title and new_title != old_title:
                    async with session_factory() as session:
                        await session.execute(
                            text("UPDATE news SET title = :title WHERE id = :id"),
                            {"title": new_title, "id": news_id},
                        )
                        await session.commit()
                    translated += 1
                else:
                    failed += 1
        except Exception as exc:
            failed += len(batch_rows)
            logger.debug("Batch translation failed at {}: {}", batch_start, exc)

        done = min(batch_start + TITLE_BATCH, total)
        if done % 100 == 0 or done == total:
            logger.info("Title translation progress: {}/{} ({} translated, {} failed)",
                        done, total, translated, failed)

        if done < total:
            await asyncio.sleep(LLM_DELAY)

    logger.info("Title translation complete: {}/{} translated, {} failed", translated, total, failed)
    return translated, failed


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

    for i, (news_id, url, source) in enumerate(rows):
        try:
            content = fetch_article_content(url)
            if content and len(content) > 50:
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
        except Exception as exc:
            skipped += 1
            logger.debug("Content fetch failed for id={}: {}", news_id, exc)

        if (i + 1) % 50 == 0 or (i + 1) == total:
            logger.info("Content backfill progress: {}/{} ({} fetched, {} skipped)",
                        i + 1, total, fetched, skipped)

        if (i + 1) < total:
            await asyncio.sleep(CONTENT_DELAY)

    logger.info("Content backfill complete: {}/{} fetched, {} skipped", fetched, total, skipped)
    return fetched, skipped


async def main():
    engine = create_async_engine(DB_URL, echo=False, pool_size=5, max_overflow=10)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    try:
        t_translated, t_failed = await backfill_titles(session_factory)
        logger.info("Title translation: {} done, {} failed", t_translated, t_failed)

        c_fetched, c_skipped = await backfill_content(session_factory)
        logger.info("Content backfill: {} done, {} skipped", c_fetched, c_skipped)

        with open("/tmp/backfill_tc_result.txt", "w") as f:
            f.write(f"Title translation: {t_translated} translated, {t_failed} failed\n")
            f.write(f"Content backfill: {c_fetched} fetched, {c_skipped} skipped\n")
        logger.info("Results written to /tmp/backfill_tc_result.txt")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
