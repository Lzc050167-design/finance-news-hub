"""Backfill article content for non-SEC-EDGAR news records.

SEC EDGAR blocks automated scraping, so we skip those URLs.
Run inside the backend container:
    docker exec -it fnh-backend python -m app.scripts.backfill_content
"""

import asyncio
import time

from sqlalchemy import text

from app.collectors.content_fetcher import fetch_article_content
from app.core.database import async_session_factory

BATCH_SIZE = 50
DELAY_BETWEEN = 1.5  # seconds between fetches


async def backfill() -> None:
    async with async_session_factory() as session:
        # Skip SEC EDGAR filings (they block automated access)
        stmt = text("""
            SELECT n.id, n.title, n.original_url, s.name as source_name
            FROM news n
            JOIN sources s ON n.source_id = s.id
            WHERE (n.content IS NULL OR n.content = '')
            AND n.original_url IS NOT NULL
            AND s.name NOT LIKE '%%SEC EDGAR%%'
            ORDER BY n.id DESC
            LIMIT :batch_size
        """)
        result = await session.execute(stmt, {"batch_size": BATCH_SIZE})
        rows = result.all()

        if not rows:
            print("No news items need content backfill.")
            return

        print(f"Found {len(rows)} news items to backfill (excluding SEC EDGAR)...\n")
        updated = 0
        failed = 0

        for news_id, title, url, source_name in rows:
            short_title = (title or "")[:55]
            print(f"  [{news_id}] ({source_name}) {short_title}...")

            content = fetch_article_content(url)
            if content:
                update_stmt = text("UPDATE news SET content = :content WHERE id = :id")
                await session.execute(update_stmt, {"content": content, "id": news_id})
                updated += 1
                print(f"         -> OK ({len(content)} chars)")
            else:
                failed += 1
                print(f"         -> empty / blocked")

            time.sleep(DELAY_BETWEEN)

        await session.commit()
        print(f"\nDone: {updated} updated, {failed} could not be fetched.")


if __name__ == "__main__":
    asyncio.run(backfill())
