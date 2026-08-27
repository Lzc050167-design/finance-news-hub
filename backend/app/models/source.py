from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Source(BaseModel):
    """News source model."""

    __tablename__ = "sources"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(30), nullable=False, default="RSS"
    )
    base_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    feed_url: Mapped[Optional[str]] = mapped_column(
        String(500), nullable=True, unique=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    fetch_interval: Mapped[int] = mapped_column(Integer, default=60)
    last_fetched_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, nullable=True
    )

    news: Mapped[List["News"]] = relationship(
        "News", back_populates="source"
    )

    def __repr__(self) -> str:
        return f"<Source(id={self.id}, name='{self.name}', type='{self.source_type}')>"
