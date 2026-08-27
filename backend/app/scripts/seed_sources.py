"""Seed RSS sources from configuration.

Run: python -m app.scripts.seed_sources
"""

import asyncio

from sqlalchemy import select

from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.models.source import Source
from app.scripts.source_config import RSS_SOURCES


async def seed_sources():
    await init_db()

    async with async_session_factory() as session:
        for src in RSS_SOURCES:
            result = await session.execute(
                select(Source).where(Source.feed_url == src["feed_url"])
            )
            existing = result.scalar_one_or_none()

            if existing:
                logger.info(f"Source '{src['name']}' already exists, skipping.")
                continue

            source = Source(
                name=src["name"],
                source_type=src["source_type"],
                base_url=src["base_url"],
                feed_url=src["feed_url"],
                enabled=src["enabled"],
                fetch_interval=src["fetch_interval"],
            )
            session.add(source)
            logger.info(f"Created source: {src['name']}")

        await session.commit()
        logger.info("Source seeding completed.")


if __name__ == "__main__":
    asyncio.run(seed_sources())
