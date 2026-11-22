import math
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import logger
from app.core.database import escape_like
from app.models.comment import Comment
from app.models.news import News
from app.schemas.news import NewsListQuery


class NewsRepository:
    """Repository for news article operations."""

    @classmethod
    async def get_list(
        cls, session: AsyncSession, query: NewsListQuery
    ) -> tuple[list[News], int]:
        """Get paginated list of published news articles with filters."""
        base_query = (
            select(News)
            .join(News.source)
            .outerjoin(News.category)
            .options(
                selectinload(News.source),
                selectinload(News.category),
            )
            .where(News.status == "published")
        )

        count_query = (
            select(func.count(News.id))
            .join(News.source)
            .outerjoin(News.category)
            .where(News.status == "published")
        )

        if query.keyword:
            escaped_kw = escape_like(query.keyword)
            keyword_filter = or_(
                News.title.ilike(f"%{escaped_kw}%", escape="\\"),
                News.summary.ilike(f"%{escaped_kw}%", escape="\\"),
            )
            base_query = base_query.where(keyword_filter)
            count_query = count_query.where(keyword_filter)

        if query.category:
            base_query = base_query.where(News.category.has(slug=query.category))
            count_query = count_query.where(News.category.has(slug=query.category))

        if query.source_id is not None:
            base_query = base_query.where(News.source_id == query.source_id)
            count_query = count_query.where(News.source_id == query.source_id)

        if query.start_date is not None:
            base_query = base_query.where(News.published_at >= query.start_date)
            count_query = count_query.where(News.published_at >= query.start_date)

        if query.end_date is not None:
            base_query = base_query.where(News.published_at <= query.end_date)
            count_query = count_query.where(News.published_at <= query.end_date)

        if query.sort == "published_asc":
            base_query = base_query.order_by(News.published_at.asc(), News.id.asc())
        else:
            base_query = base_query.order_by(News.published_at.desc(), News.id.desc())

        offset = (query.page - 1) * query.page_size
        base_query = base_query.offset(offset).limit(query.page_size)

        logger.debug(
            f"Fetching news list: page={query.page}, page_size={query.page_size}"
        )

        result = await session.execute(base_query)
        items = list(result.scalars().all())

        count_result = await session.execute(count_query)
        total = count_result.scalar_one()

        return items, total

    @classmethod
    async def get_by_id(
        cls, session: AsyncSession, news_id: int
    ) -> Optional[News]:
        """Get a single news article by ID with source and category loaded."""
        query = (
            select(News)
            .where(News.id == news_id)
            .options(
                selectinload(News.source),
                selectinload(News.category),
            )
        )

        result = await session.execute(query)
        return result.scalar_one_or_none()

    @classmethod
    async def get_approved_comments(
        cls, session: AsyncSession, news_id: int
    ) -> list[Comment]:
        """Get approved comments for a news article with user info loaded."""
        query = (
            select(Comment)
            .where(Comment.news_id == news_id, Comment.status == "approved")
            .options(selectinload(Comment.user))
            .order_by(Comment.created_at.asc())
        )

        result = await session.execute(query)
        return list(result.scalars().all())
