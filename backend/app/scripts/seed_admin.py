"""Seed default admin user.

Run: python -m app.scripts.seed_admin

The admin password must be set via ADMIN_PASSWORD environment variable.
If ADMIN_PASSWORD is 'replace_me' or empty, the script will NOT create
the admin user for safety.
"""

import asyncio

from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.core.security import hash_password
from app.models.user import User


async def seed_admin():
    # Safety check: don't create admin with default/empty password
    if not settings.ADMIN_PASSWORD or settings.ADMIN_PASSWORD == "replace_me":
        logger.warning(
            "ADMIN_PASSWORD is not set or is default value. "
            "Skipping admin creation for safety. "
            "Set ADMIN_PASSWORD in .env and re-run."
        )
        return

    await init_db()

    async with async_session_factory() as session:
        # Check if admin already exists
        result = await session.execute(
            select(User).where(User.username == settings.ADMIN_USERNAME)
        )
        existing = result.scalar_one_or_none()

        if existing:
            logger.info(f"Admin user '{settings.ADMIN_USERNAME}' already exists.")
            return

        admin = User(
            username=settings.ADMIN_USERNAME,
            email=settings.ADMIN_EMAIL,
            password_hash=hash_password(settings.ADMIN_PASSWORD),
            role="admin",
            is_active=True,
        )
        session.add(admin)
        await session.commit()
        logger.info(f"Admin user '{settings.ADMIN_USERNAME}' created successfully.")


if __name__ == "__main__":
    asyncio.run(seed_admin())
