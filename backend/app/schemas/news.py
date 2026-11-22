from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class NewsListItem(BaseModel):
    id: int
    title: str
    summary: Optional[str] = None
    source_name: str = ""
    source_id: int
    category_slug: Optional[str] = None
    category_name: Optional[str] = None
    author: Optional[str] = None
    published_at: Optional[datetime] = None
    original_url: Optional[str] = None
    image_url: Optional[str] = None
    status: str = "published"

    model_config = {"from_attributes": True}


class NewsDetail(NewsListItem):
    content: Optional[str] = None
    content_hash: Optional[str] = None
    language: str = "en"
    translation_count: int = 0
    collected_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    updated_at: Optional[datetime] = None


class NewsListQuery(BaseModel):
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    keyword: Optional[str] = None
    category: Optional[str] = None
    source_id: Optional[int] = None
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    sort: str = Field(default="published_desc", pattern="^(published_desc|published_asc)$")


class PaginatedResponse(BaseModel):
    items: list
    page: int
    page_size: int
    total: int
    total_pages: int
