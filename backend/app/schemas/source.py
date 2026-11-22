from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class SourceOut(BaseModel):
    id: int
    name: str
    source_type: str
    base_url: Optional[str] = None
    feed_url: Optional[str] = None
    enabled: bool = True
    fetch_interval: int = 60
    last_fetched_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class SourceCreate(BaseModel):
    name: str
    source_type: str = "RSS"
    base_url: Optional[str] = None
    feed_url: Optional[str] = None
    enabled: bool = True
    fetch_interval: int = 60


class SourceUpdate(BaseModel):
    name: Optional[str] = None
    source_type: Optional[str] = None
    base_url: Optional[str] = None
    feed_url: Optional[str] = None
    enabled: Optional[bool] = None
    fetch_interval: Optional[int] = None
