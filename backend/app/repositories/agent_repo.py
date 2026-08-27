"""Repository for agent session and message persistence."""

from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.models.agent_message import AgentMessage
from app.models.agent_session import AgentSession


class AgentRepository:
    """Repository for agent-related database operations."""

    @classmethod
    async def create_session(
        cls,
        session: AsyncSession,
        user_id: int,
        title: Optional[str] = None,
    ) -> AgentSession:
        """Create a new agent conversation session."""
        agent_session = AgentSession(
            user_id=user_id,
            title=title or "New Conversation",
        )
        session.add(agent_session)
        await session.flush()
        logger.info("Created agent session id={} for user_id={}", agent_session.id, user_id)
        return agent_session

    @classmethod
    async def get_session(
        cls,
        session: AsyncSession,
        session_id: int,
        user_id: int,
    ) -> Optional[AgentSession]:
        """Get a session by ID, ensuring it belongs to the user."""
        stmt = select(AgentSession).where(
            AgentSession.id == session_id,
            AgentSession.user_id == user_id,
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @classmethod
    async def list_sessions(
        cls,
        session: AsyncSession,
        user_id: int,
        limit: int = 20,
    ) -> list[AgentSession]:
        """List recent sessions for a user."""
        stmt = (
            select(AgentSession)
            .where(AgentSession.user_id == user_id)
            .order_by(AgentSession.last_interaction_at.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    async def touch_session(
        cls,
        session: AsyncSession,
        agent_session: AgentSession,
    ) -> None:
        """Update the last_interaction_at timestamp."""
        from datetime import datetime, timezone

        agent_session.last_interaction_at = datetime.now(timezone.utc)
        await session.flush()

    @classmethod
    async def save_message(
        cls,
        session: AsyncSession,
        session_id: int,
        role: str,
        content: str,
        tool_calls: list[dict] | None = None,
        citations: list[dict] | None = None,
        token_usage: int | None = None,
    ) -> AgentMessage:
        """Save a message to the agent session."""
        import json

        message = AgentMessage(
            session_id=session_id,
            role=role,
            content=content,
            tool_calls=json.dumps(tool_calls, ensure_ascii=False) if tool_calls else None,
            citations=json.dumps(citations, ensure_ascii=False) if citations else None,
            token_usage=token_usage,
        )
        session.add(message)
        await session.flush()
        return message

    @classmethod
    async def get_recent_messages(
        cls,
        session: AsyncSession,
        session_id: int,
        limit: int = 20,
    ) -> list[AgentMessage]:
        """Get recent messages for a session, ordered chronologically."""
        stmt = (
            select(AgentMessage)
            .where(AgentMessage.session_id == session_id)
            .order_by(AgentMessage.created_at.desc())
            .limit(limit)
        )
        result = await session.execute(stmt)
        messages = list(result.scalars().all())
        messages.reverse()  # chronological order
        return messages

    @classmethod
    async def get_messages(
        cls,
        session: AsyncSession,
        session_id: int,
    ) -> list[AgentMessage]:
        """Get all messages for a session."""
        stmt = (
            select(AgentMessage)
            .where(AgentMessage.session_id == session_id)
            .order_by(AgentMessage.created_at.asc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())

    @classmethod
    async def delete_session(
        cls,
        session: AsyncSession,
        agent_session: AgentSession,
    ) -> None:
        """Delete a session and its messages."""
        # Delete messages first
        from sqlalchemy import delete

        stmt = delete(AgentMessage).where(AgentMessage.session_id == agent_session.id)
        await session.execute(stmt)
        await session.delete(agent_session)
        await session.flush()
        logger.info("Deleted agent session id={}", agent_session.id)
