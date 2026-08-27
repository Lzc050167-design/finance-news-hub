"""News view tracking model for recommendation system."""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class NewsView(Base):
    """Tracks when a user views a news article."""

    __tablename__ = "news_views"
    __table_args__ = (
        Index("idx_news_views_user_news", "user_id", "news_id"),
        Index("idx_news_views_news_id", "news_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    news_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("news.id", ondelete="CASCADE"), nullable=False
    )
    viewed_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        return f"<NewsView(user_id={self.user_id}, news_id={self.news_id})>"
