"""Quick test: run collection for 2 sources and print results."""
import asyncio
import sys
import io

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from sqlalchemy import select
from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.models.source import Source
from app.models.news import News
from app.services.collection import CollectionService


async def main():
    await init_db()

    test_source_ids = [12, 25]  # 财联社-电报(id=12), Hacker News(id=25)

    for sid in test_source_ids:
        async with async_session_factory() as session:
            result = await session.execute(select(Source).where(Source.id == sid))
            source = result.scalar_one_or_none()
            if not source:
                print(f"[SKIP] Source id={sid} not found")
                continue
            print(f"\n{'='*60}")
            print(f"Collecting: {source.name} (id={source.id})")
            print(f"Feed: {source.feed_url}")
            print(f"{'='*60}")

        try:
            stats = await CollectionService.run_collection(sid)
            print(f"Stats: {stats}")
        except Exception as e:
            print(f"Error: {e}")

    # Show what we got
    async with async_session_factory() as session:
        result = await session.execute(
            select(News).order_by(News.id.desc()).limit(10)
        )
        news_list = result.scalars().all()
        print(f"\n{'='*60}")
        print(f"Latest {len(news_list)} news in DB:")
        print(f"{'='*60}")
        for n in news_list:
            print(f"  [{n.id}] {n.title}")
            print(f"       source_id={n.source_id}  category_id={n.category_id}")
            print(f"       url={n.original_url[:80]}...")
            content_len = len(n.content) if n.content else 0
            print(f"       content_length={content_len}")
            print()


if __name__ == "__main__":
    asyncio.run(main())
