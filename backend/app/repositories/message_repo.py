from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import logger
from app.models.message import Message
from app.models.user import User


class MessageRepository:
    """Repository for private message operations."""

    @classmethod
    async def send(
        cls,
        session: AsyncSession,
        sender_id: int,
        receiver_id: int,
        content: str,
    ) -> Message:
        """Send a private message."""
        message = Message(
            sender_id=sender_id,
            receiver_id=receiver_id,
            content=content,
        )
        session.add(message)
        await session.flush()
        logger.info("Message sent from {} to {} (id={})", sender_id, receiver_id, message.id)
        return message

    @classmethod
    async def get_conversation(
        cls,
        session: AsyncSession,
        user_id: int,
        other_user_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Message]:
        """Get messages between two users."""
        stmt = (
            select(Message)
            .where(
                (
                    (Message.sender_id == user_id) & (Message.receiver_id == other_user_id)
                )
                | (
                    (Message.sender_id == other_user_id) & (Message.receiver_id == user_id)
                )
            )
            .options(
                selectinload(Message.sender),
                selectinload(Message.receiver),
            )
            .order_by(Message.created_at.asc())
            .offset(offset)
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    async def get_conversations(
        cls,
        session: AsyncSession,
        user_id: int,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        """Get conversation list for a user (latest message with each contact)."""
        from sqlalchemy import case

        # Subquery to get the latest message id for each conversation partner
        subq = (
            select(
                func.max(Message.id).label("max_id"),
                func.if_(
                    Message.sender_id == user_id,
                    Message.receiver_id,
                    Message.sender_id,
                ).label("partner_id"),
            )
            .where(
                (Message.sender_id == user_id) | (Message.receiver_id == user_id)
            )
            .group_by("partner_id")
            .subquery()
        )

        stmt = (
            select(Message)
            .join(subq, Message.id == subq.c.max_id)
            .options(
                selectinload(Message.sender),
                selectinload(Message.receiver),
            )
            .order_by(Message.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await session.execute(stmt)
        messages = list(result.scalars().all())

        # Batch-fetch unread counts in a single query instead of N+1
        partner_ids = [
            msg.sender_id if msg.sender_id != user_id else msg.receiver_id
            for msg in messages
        ]

        unread_map: dict[int, int] = {}
        if partner_ids:
            unread_stmt = (
                select(
                    Message.sender_id,
                    func.count(Message.id).label("cnt"),
                )
                .where(
                    Message.sender_id.in_(partner_ids),
                    Message.receiver_id == user_id,
                    Message.is_read == False,
                )
                .group_by(Message.sender_id)
            )
            unread_result = await session.execute(unread_stmt)
            unread_map = {row.sender_id: row.cnt for row in unread_result}

        conversations = []
        for msg in messages:
            partner = msg.sender if msg.sender_id != user_id else msg.receiver
            conversations.append({
                "partner": partner,
                "last_message": msg,
                "unread_count": unread_map.get(partner.id, 0),
            })

        return conversations

    @classmethod
    async def mark_as_read(
        cls,
        session: AsyncSession,
        user_id: int,
        sender_id: int,
    ) -> int:
        """Mark all messages from sender to user as read. Returns count of updated messages."""
        stmt = (
            select(Message)
            .where(
                Message.sender_id == sender_id,
                Message.receiver_id == user_id,
                Message.is_read == False,
            )
        )
        result = await session.execute(stmt)
        messages = list(result.scalars().all())
        count = len(messages)
        for msg in messages:
            msg.is_read = True
        await session.flush()
        if count > 0:
            logger.info("Marked {} messages from {} to {} as read", count, sender_id, user_id)
        return count

    @classmethod
    async def get_unread_count(
        cls,
        session: AsyncSession,
        user_id: int,
    ) -> int:
        """Get total unread message count for a user."""
        stmt = select(func.count(Message.id)).where(
            Message.receiver_id == user_id,
            Message.is_read == False,
        )
        result = await session.execute(stmt)
        return result.scalar_one()
