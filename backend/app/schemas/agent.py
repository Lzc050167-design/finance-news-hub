from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class SessionCreate(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)


class SessionOut(BaseModel):
    id: int
    user_id: int
    title: Optional[str] = None
    created_at: Optional[datetime] = None
    last_interaction_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)


class Citation(BaseModel):
    index: int
    title: str
    source: str
    published_at: Optional[str] = None
    url: Optional[str] = None
    origin: str = "local"


class ToolCallInfo(BaseModel):
    name: str
    arguments: dict
    result_summary: str
    status: str = "ok"
    searched: bool = False
    count: int = 0
    scope: dict = Field(default_factory=dict)
    message: str = ""
    action: Optional[str] = None


class ChatResponse(BaseModel):
    message_id: int
    content: str
    citations: list[Citation] = []
    tool_calls: list[ToolCallInfo] = []
    token_usage: Optional[int] = None
