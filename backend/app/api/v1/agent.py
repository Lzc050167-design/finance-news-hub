"""Agent API routes — session management and chat endpoint."""

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.service import AgentService
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import NotFoundException
from app.core.logging import logger
from app.core.rate_limit import agent_limiter, require_rate_limit
from app.models.agent_message import AgentMessage
from app.models.user import User
from app.repositories.agent_repo import AgentRepository
from app.schemas.agent import ChatRequest, ChatResponse, Citation, SessionCreate, SessionOut, ToolCallInfo

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


@router.post("/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
async def create_session(
    data: SessionCreate,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new agent conversation session."""
    agent_session = await AgentRepository.create_session(
        session, user_id=current_user.id, title=data.title
    )
    await session.commit()
    return agent_session


@router.get("/sessions", response_model=list[SessionOut])
async def list_sessions(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the current user's agent sessions."""
    sessions = await AgentRepository.list_sessions(session, current_user.id)
    return sessions


@router.get("/sessions/{session_id}", response_model=SessionOut)
async def get_session(
    session_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a specific agent session."""
    agent_session = await AgentRepository.get_session(session, session_id, current_user.id)
    if agent_session is None:
        raise NotFoundException(f"Session with id={session_id} not found")
    return agent_session


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete an agent session and all its messages."""
    agent_session = await AgentRepository.get_session(session, session_id, current_user.id)
    if agent_session is None:
        raise NotFoundException(f"Session with id={session_id} not found")
    await AgentRepository.delete_session(session, agent_session)
    await session.commit()


@router.post(
    "/sessions/{session_id}/chat",
    response_model=ChatResponse,
)
async def chat(
    session_id: int,
    data: ChatRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_rate_limit(agent_limiter)),
):
    """Send a message to the agent and get a response.

    This triggers the full agent loop: LLM call → tool execution →
    follow-up LLM call → final response.
    """
    agent_session = await AgentRepository.get_session(session, session_id, current_user.id)
    if agent_session is None:
        raise NotFoundException(f"Session with id={session_id} not found")

    service = AgentService(session, agent_session)

    try:
        response = await service.chat(data.message)
    except Exception as exc:
        import traceback
        logger.error("Agent chat error: {} - {}", type(exc).__name__, exc)
        logger.error("Traceback: {}", traceback.format_exc())
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Failed to get response from the AI model. Please try again.",
        )

    return response


@router.get(
    "/sessions/{session_id}/messages",
    response_model=list[dict],
)
async def get_messages(
    session_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get all messages in an agent session."""
    agent_session = await AgentRepository.get_session(session, session_id, current_user.id)
    if agent_session is None:
        raise NotFoundException(f"Session with id={session_id} not found")

    messages = await AgentRepository.get_messages(session, session_id)

    result = []
    for msg in messages:
        tool_calls = None
        if msg.tool_calls:
            try:
                tool_calls = json.loads(msg.tool_calls)
            except json.JSONDecodeError:
                tool_calls = None

        citations = None
        if msg.citations:
            try:
                citations = json.loads(msg.citations)
            except json.JSONDecodeError:
                citations = None

        result.append({
            "id": msg.id,
            "role": msg.role,
            "content": msg.content,
            "tool_calls": tool_calls,
            "citations": citations,
            "token_usage": msg.token_usage,
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        })

    return result
