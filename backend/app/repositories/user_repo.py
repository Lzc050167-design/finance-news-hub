from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.core.security import hash_password, verify_password
from app.models.user import User


class UserRepository:
    """Repository for user operations."""

    @classmethod
    async def get_by_id(
        cls, session: AsyncSession, user_id: int
    ) -> Optional[User]:
        """Get user by ID."""
        stmt = select(User).where(User.id == user_id)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    async def get_by_username(
        cls, session: AsyncSession, username: str
    ) -> Optional[User]:
        """Get user by username."""
        stmt = select(User).where(User.username == username)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    async def get_by_email(
        cls, session: AsyncSession, email: str
    ) -> Optional[User]:
        """Get user by email."""
        stmt = select(User).where(User.email == email)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    async def create(
        cls,
        session: AsyncSession,
        username: str,
        email: str,
        password: str,
        role: str = "user",
    ) -> User:
        """Create a new user with hashed password."""
        user = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
        )
        session.add(user)
        await session.flush()
        logger.info("Created user '{}' (id={}, role={})", username, user.id, role)
        return user

    @classmethod
    async def authenticate(
        cls, session: AsyncSession, username: str, password: str
    ) -> Optional[User]:
        """Verify credentials and return user if valid."""
        user = await cls.get_by_username(session, username)
        if user is None:
            return None
        if not verify_password(password, user.password_hash):
            return None
        if not user.is_active:
            return None
        return user
