from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class CommentCreate(BaseModel):
    content: str = Field(..., min_length=1, max_length=2000)
    parent_id: Optional[int] = None


class CommentOut(BaseModel):
    id: int
    news_id: int
    user_id: int
    username: str = ""
    content: str
    status: str
    parent_id: Optional[int] = None
    reply_to_user_id: Optional[int] = None
    reply_to_username: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class CommentModerateRequest(BaseModel):
    status: str = Field(..., pattern="^(approved|rejected)$")
