from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import logger
from app.models.follow import Follow
from app.models.user import User


class FollowRepository:
    """Repository for follow operations."""

    @classmethod
    async def follow(
        cls,
        session: AsyncSession,
        follower_id: int,
        following_id: int,
    ) -> Follow:
        """Create a follow relationship."""
        follow = Follow(
            follower_id=follower_id,
            following_id=following_id,
        )
        session.add(follow)
        await session.flush()
        logger.info("User {} followed user {}", follower_id, following_id)
        return follow

    @classmethod
    async def unfollow(
        cls,
        session: AsyncSession,
        follower_id: int,
        following_id: int,
    ) -> bool:
        """Remove a follow relationship. Returns True if deleted."""
        stmt = select(Follow).where(
            Follow.follower_id == follower_id,
            Follow.following_id == following_id,
        )
        result = await session.execute(stmt)
        follow = result.scalar_one_or_none()
        if follow:
            await session.delete(follow)
            await session.flush()
            logger.info("User {} unfollowed user {}", follower_id, following_id)
            return True
        return False

    @classmethod
    async def is_following(
        cls,
        session: AsyncSession,
        follower_id: int,
        following_id: int,
    ) -> bool:
        """Check if follower_id is following following_id."""
        stmt = select(Follow.id).where(
            Follow.follower_id == follower_id,
            Follow.following_id == following_id,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none() is not None

    @classmethod
    async def get_followers(
        cls,
        session: AsyncSession,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[User], int]:
        """Get followers of a user. Returns (users, total_count)."""
        # Count
        count_stmt = select(func.count(Follow.id)).where(
            Follow.following_id == user_id
        )
        count_result = await session.execute(count_stmt)
        total = count_result.scalar_one()

        # Get users
        stmt = (
            select(User)
            .join(Follow, Follow.follower_id == User.id)
            .where(Follow.following_id == user_id)
            .order_by(Follow.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await session.execute(stmt)
        users = list(result.scalars().all())
        return users, total

    @classmethod
    async def get_following(
        cls,
        session: AsyncSession,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[User], int]:
        """Get users that user_id is following. Returns (users, total_count)."""
        # Count
        count_stmt = select(func.count(Follow.id)).where(
            Follow.follower_id == user_id
        )
        count_result = await session.execute(count_stmt)
        total = count_result.scalar_one()

        # Get users
        stmt = (
            select(User)
            .join(Follow, Follow.following_id == User.id)
            .where(Follow.follower_id == user_id)
            .order_by(Follow.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await session.execute(stmt)
        users = list(result.scalars().all())
        return users, total

    @classmethod
    async def get_follow_counts(
        cls,
        session: AsyncSession,
        user_id: int,
    ) -> dict[str, int]:
        """Get follower and following counts for a user."""
        followers_stmt = select(func.count(Follow.id)).where(
            Follow.following_id == user_id
        )
        following_stmt = select(func.count(Follow.id)).where(
            Follow.follower_id == user_id
        )
        followers_result = await session.execute(followers_stmt)
        following_result = await session.execute(following_stmt)
        return {
            "followers": followers_result.scalar_one(),
            "following": following_result.scalar_one(),
        }
