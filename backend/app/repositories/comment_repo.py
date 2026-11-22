from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import logger
from app.models.comment import Comment
from app.models.user import User


class CommentRepository:
    """Repository for comment operations."""

    @classmethod
    async def create(
        cls,
        session: AsyncSession,
        news_id: int,
        user_id: int,
        content: str,
        parent_id: Optional[int] = None,
    ) -> Comment:
        """Create a new comment."""
        comment = Comment(
            news_id=news_id,
            user_id=user_id,
            content=content,
            status="approved",
            parent_id=parent_id,
        )
        session.add(comment)
        await session.flush()
        logger.info("Created comment id={} for news_id={} by user_id={}",
                     comment.id, news_id, user_id)
        return comment

    @classmethod
    async def get_by_id(
        cls, session: AsyncSession, comment_id: int
    ) -> Optional[Comment]:
        """Get a comment by ID with user info."""
        stmt = (
            select(Comment)
            .where(Comment.id == comment_id)
            .options(selectinload(Comment.user))
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    async def get_by_news(
        cls,
        session: AsyncSession,
        news_id: int,
        status_filter: Optional[str] = None,
    ) -> list[Comment]:
        """Get comments for a news article, optionally filtered by status."""
        stmt = (
            select(Comment)
            .where(Comment.news_id == news_id)
            .options(
                selectinload(Comment.user),
                selectinload(Comment.parent).selectinload(Comment.user),
            )
            .order_by(Comment.created_at.asc())
        )
        if status_filter:
            stmt = stmt.where(Comment.status == status_filter)

        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    async def get_pending(
        cls, session: AsyncSession, limit: int = 50
    ) -> list[Comment]:
        """Get pending comments for moderation."""
        stmt = (
            select(Comment)
            .where(Comment.status == "pending")
            .options(selectinload(Comment.user))
            .order_by(Comment.created_at.asc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    async def update_status(
        cls,
        session: AsyncSession,
        comment: Comment,
        new_status: str,
    ) -> Comment:
        """Update comment status (approve/reject)."""
        comment.status = new_status
        await session.flush()
        logger.info("Updated comment id={} status to '{}'", comment.id, new_status)
        return comment

    @classmethod
    async def delete(
        cls, session: AsyncSession, comment: Comment
    ) -> None:
        """Delete a comment."""
        await session.delete(comment)
        await session.flush()
        logger.info("Deleted comment id={}", comment.id)

    @classmethod
    async def count_pending(cls, session: AsyncSession) -> int:
        """Count pending comments."""
        stmt = select(func.count(Comment.id)).where(Comment.status == "pending")
        result = await session.execute(stmt)
        return result.scalar_one()
