from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class News(BaseModel):
    """News article model."""

    __tablename__ = "news"
    __table_args__ = (
        Index("idx_news_category_published", "category_id", "published_at"),
        Index("idx_news_source_published", "source_id", "published_at"),
    )

    source_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("sources.id"),
        nullable=False
    )
    category_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("categories.id"),
        nullable=True
    )
    external_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    content: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    original_url: Mapped[Optional[str]] = mapped_column(
        String(768), nullable=True, unique=True
    )
    image_url: Mapped[Optional[str]] = mapped_column(String(768), nullable=True)
    author: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    published_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True, index=True
    )
    collected_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), nullable=False
    )
    language: Mapped[str] = mapped_column(String(20), default="en")
    content_hash: Mapped[Optional[str]] = mapped_column(
        String(64), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="published", index=True)
    translation_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    source: Mapped["Source"] = relationship(
        "Source", back_populates="news"
    )
    category: Mapped[Optional["Category"]] = relationship(
        "Category", back_populates="news"
    )
    comments: Mapped[List["Comment"]] = relationship(
        "Comment", back_populates="news"
    )

    def __repr__(self) -> str:
        return f"<News(id={self.id}, title='{self.title[:50]}')>"
