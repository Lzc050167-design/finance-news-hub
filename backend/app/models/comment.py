from typing import List, Optional

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Comment(BaseModel):
    """Comment model."""

    __tablename__ = "comments"
    __table_args__ = (
        Index("idx_comments_news_id", "news_id"),
        Index("idx_comments_user_id", "user_id"),
        Index("idx_comments_news_status", "news_id", "status"),
    )

    news_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("news.id"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="approved")
    parent_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("comments.id", ondelete="CASCADE"), nullable=True
    )

    news: Mapped["News"] = relationship(
        "News", back_populates="comments"
    )
    user: Mapped["User"] = relationship(
        "User", back_populates="comments"
    )
    parent: Mapped[Optional["Comment"]] = relationship(
        "Comment", remote_side="Comment.id", foreign_keys=[parent_id]
    )
    replies: Mapped[List["Comment"]] = relationship(
        "Comment", back_populates="parent", cascade="all, delete-orphan"
    )

    def __repr__(self) -> str:
        return f"<Comment(id={self.id}, news_id={self.news_id}, user_id={self.user_id})>"
