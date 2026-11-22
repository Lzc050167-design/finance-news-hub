"""Seed initial categories into the database.

Run: python -m app.scripts.seed_categories
"""

import asyncio

from sqlalchemy import select

from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.models.category import Category

CATEGORIES = [
    # 00 — 月度核心要点（人工策划/编辑精选）
    ("月度核心要点", "monthly-highlights", "月度重大事件总结、行业趋势洞察、核心要点提炼"),
    # 01 — 大模型与产品发布
    ("大模型与产品发布", "llm-products", "大语言模型、AI产品发布、模型能力更新、定价变化"),
    # 02 — 算力芯片与基础设施
    ("算力芯片与基础设施", "compute-infra", "GPU芯片、算力集群、数据中心、云计算、自研芯片、国产替代"),
    # 03 — AI Agent与行业应用
    ("AI Agent与行业应用", "ai-agent", "AI智能体、行业落地应用、企业AI解决方案、AI赋能"),
    # 04 — 具身智能与机器人
    ("具身智能与机器人", "embodied-ai", "人形机器人、具身智能、自动驾驶、无人机"),
    # 05 — 政策监管与标准
    ("政策监管与标准", "policy-regulation", "AI政策法规、行业标准、数据安全、伦理规范、安全红线"),
    # 06 — 融资并购与商业动态
    ("融资并购与商业动态", "funding-ma", "AI公司融资、并购、IPO、商业合作、财报、战略信号"),
    # 07 — 开源与开发者生态
    ("开源与开发者生态", "open-source", "开源模型、开发者工具、技术社区、GitHub生态"),
    # 兜底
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
