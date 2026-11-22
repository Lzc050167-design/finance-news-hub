"""Quick test of content fetcher on sample URLs."""
from app.collectors.content_fetcher import fetch_article_content

# Get some actual URLs from the DB
import asyncio
from sqlalchemy import select, text
from app.core.database import async_session_factory
from app.models.news import News

async def get_sample_urls():
    async with async_session_factory() as session:
        # Get a few different source types
        stmt = text("""
            SELECT n.id, n.title, n.original_url, s.name as source_name
            FROM news n JOIN sources s ON n.source_id = s.id
            WHERE (n.content IS NULL OR n.content = '')
            AND n.original_url IS NOT NULL
            ORDER BY n.id DESC
            LIMIT 20
        """)
        result = await session.execute(stmt)
        rows = result.all()
        return [(r[0], r[1], r[2], r[3]) for r in rows]

rows = asyncio.run(get_sample_urls())
print(f"Found {len(rows)} sample news items\n")

for news_id, title, url, source in rows:
    short_title = (title or '')[:50]
    content = fetch_article_content(url)
    status = f"{len(content)} chars" if content else "EMPTY"
    print(f"[{news_id}] ({source}) {short_title}... -> {status}")
    if content:
        print(f"     Preview: {content[:150]}...")
    print()
