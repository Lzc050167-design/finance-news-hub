from datetime import datetime
from typing import List, Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class AgentSession(BaseModel):
    """Agent session model."""

    __tablename__ = "agent_sessions"

    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    title: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    last_interaction_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )

    user: Mapped["User"] = relationship(
        "User", back_populates="sessions"
    )
    messages: Mapped[List["AgentMessage"]] = relationship(
        "AgentMessage",
        back_populates="session",
        cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<AgentSession(id={self.id}, user_id={self.user_id})>"
