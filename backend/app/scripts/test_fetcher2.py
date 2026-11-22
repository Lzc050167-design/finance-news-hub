"""Test content fetcher on non-SEC sources."""
from app.collectors.content_fetcher import fetch_article_content
import asyncio
from sqlalchemy import text
from app.core.database import async_session_factory

async def get_test_urls():
    async with async_session_factory() as session:
        stmt = text("""
            SELECT n.id, n.title, n.original_url, s.name
            FROM news n JOIN sources s ON n.source_id = s.id
            WHERE s.name NOT LIKE '%%SEC EDGAR%%'
            AND (n.content IS NULL OR n.content = '')
            ORDER BY n.id DESC LIMIT 10
        """)
        result = await session.execute(stmt)
        return [(r[0], r[1], r[2], r[3]) for r in result.all()]

rows = asyncio.run(get_test_urls())
print(f"Testing {len(rows)} URLs...\n")

for news_id, title, url, source in rows:
    short_title = (title or '')[:55]
    content = fetch_article_content(url)
    status = f"{len(content)} chars" if content else "EMPTY"
    print(f"[{news_id}] ({source}) {short_title}")
    print(f"     URL: {url}")
    print(f"     -> {status}")
    if content:
        # Show first 200 chars of extracted content
        preview = content[:200].replace('\n', ' ')
        print(f"     Preview: {preview}...")
    print()
