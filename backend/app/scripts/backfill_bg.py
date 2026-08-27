"""Backfill remaining non-SEC-EDGAR news content. Runs in background."""
import asyncio
import time
from sqlalchemy import text
from app.collectors.content_fetcher import fetch_article_content
from app.core.database import async_session_factory

async def backfill():
    async with async_session_factory() as session:
        stmt = text("""
            SELECT n.id, n.title, n.original_url, s.name
            FROM news n JOIN sources s ON n.source_id = s.id
            WHERE (n.content IS NULL OR n.content = '')
            AND n.original_url IS NOT NULL
            AND s.name NOT LIKE '%%SEC EDGAR%%'
            ORDER BY n.id DESC LIMIT 100
        """)
        result = await session.execute(stmt)
        rows = result.all()

        if not rows:
            with open('/tmp/backfill_result.txt', 'w') as f:
                f.write('No items need backfill.\n')
            return

        updated = 0
        failed = 0
        lines = []

        for news_id, title, url, source_name in rows:
            content = fetch_article_content(url)
            if content:
                update_stmt = text("UPDATE news SET content = :c WHERE id = :i")
                await session.execute(update_stmt, {"c": content, "i": news_id})
                updated += 1
                lines.append(f"[{news_id}] OK ({len(content)} chars) - {(title or '')[:50]}")
            else:
                failed += 1
                lines.append(f"[{news_id}] EMPTY - {(title or '')[:50]}")
            time.sleep(1.0)

        await session.commit()
        summary = f"Done: {updated} updated, {failed} failed out of {len(rows)}\n"
        with open('/tmp/backfill_result.txt', 'w') as f:
            f.write(summary + '\n'.join(lines) + '\n')

if __name__ == "__main__":
    asyncio.run(backfill())
