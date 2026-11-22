from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.logging import logger
from app.models.user import User
from app.repositories.follow_repo import FollowRepository
from app.repositories.user_repo import UserRepository
from app.schemas.social import UserProfile

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get(
    "/{user_id}",
    response_model=UserProfile,
)
async def get_user_profile(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get user profile with follow counts and follow status."""
    user = await UserRepository.get_by_id(session, user_id)
    if user is None:
        raise NotFoundException(f"User with id={user_id} not found")

    follow_counts = await FollowRepository.get_follow_counts(session, user_id)
    is_following = False
    if current_user.id != user_id:
        is_following = await FollowRepository.is_following(
            session, current_user.id, user_id
        )

    return UserProfile(
        id=user.id,
        username=user.username,
        email=user.email if current_user.id == user_id or current_user.role == "admin" else None,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
        followers_count=follow_counts["followers"],
        following_count=follow_counts["following"],
        is_following=is_following,
    )


@router.post(
    "/{user_id}/follow",
    status_code=status.HTTP_201_CREATED,
)
async def follow_user(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Follow a user."""
    if current_user.id == user_id:
        raise BadRequestException("Cannot follow yourself")

    target_user = await UserRepository.get_by_id(session, user_id)
    if target_user is None:
        raise NotFoundException(f"User with id={user_id} not found")

    # Check if already following (fast path)
    is_following = await FollowRepository.is_following(
        session, current_user.id, user_id
    )
    if is_following:
        raise BadRequestException("Already following this user")

    try:
        await FollowRepository.follow(session, current_user.id, user_id)
        await session.commit()
    except IntegrityError:
        # Unique constraint uq_follow_pair caught a concurrent duplicate
        await session.rollback()
        raise BadRequestException("Already following this user")

    logger.info("User {} followed user {}", current_user.id, user_id)
    return {"message": "Followed successfully"}


@router.delete(
    "/{user_id}/follow",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unfollow_user(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Unfollow a user."""
    deleted = await FollowRepository.unfollow(session, current_user.id, user_id)
    if not deleted:
        raise BadRequestException("Not following this user")
    await session.commit()
    logger.info("User {} unfollowed user {}", current_user.id, user_id)


@router.get(
    "/{user_id}/followers",
)
async def get_followers(
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_db),
):
    """Get followers of a user."""
    users, total = await FollowRepository.get_followers(
        session, user_id, limit, offset
    )
    return {
        "items": [
            {"id": u.id, "username": u.username, "role": u.role}
            for u in users
        ],
        "total": total,
    }


@router.get(
    "/{user_id}/following",
)
async def get_following(
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_db),
):
    """Get users that a user is following."""
    users, total = await FollowRepository.get_following(
        session, user_id, limit, offset
    )
    return {
        "items": [
            {"id": u.id, "username": u.username, "role": u.role}
            for u in users
        ],
        "total": total,
    }
