"""Seed initial categories into the database.

Run: python -m app.scripts.seed_categories
"""

import asyncio

from sqlalchemy import select

from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.models.category import Category

CATEGORIES = [
    ("宏观经济", "macro-economy", "GDP、CPI、利率、央行政策等宏观经济新闻"),
    ("股票", "stocks", "A股、港股、美股及上市公司动态"),
    ("基金", "funds", "基金、ETF、公募、私募相关"),
    ("债券", "bonds", "国债、企业债、利率走势等"),
    ("外汇", "forex", "汇率、外汇市场动态"),
    ("科技", "technology", "科技行业综合新闻"),
    ("人工智能", "ai", "AI、大模型、芯片、算力、机器人"),
    ("新能源", "new-energy", "电动车、电池、光伏、储能"),
    ("房地产", "real-estate", "楼市、地产、房贷、住房政策"),
    ("公司动态", "corporate", "企业财报、并购、管理层变动"),
    ("国际财经", "global-finance", "国际经济组织、跨国财经动态"),
    ("其他", "other", "未分类新闻"),
]


async def seed_categories():
    await init_db()

    async with async_session_factory() as session:
        for name, slug, description in CATEGORIES:
            result = await session.execute(
                select(Category).where(Category.slug == slug)
            )
            existing = result.scalar_one_or_none()

            if existing:
                logger.info(f"Category '{slug}' already exists, skipping.")
                continue

            category = Category(
                name=name,
                slug=slug,
                description=description,
            )
            session.add(category)
            logger.info(f"Created category: {name} ({slug})")

        await session.commit()
        logger.info("Category seeding completed.")


if __name__ == "__main__":
    asyncio.run(seed_categories())
