from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class UserProfile(BaseModel):
    """User profile response."""
    id: int
    username: str
    email: Optional[str] = None
    role: str
    is_active: bool
    created_at: Optional[datetime] = None
    followers_count: int = 0
    following_count: int = 0
    is_following: bool = False

    model_config = {"from_attributes": True}


class FollowOut(BaseModel):
    """Follow relationship response."""
    id: int
    follower_id: int
    following_id: int
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class MessageCreate(BaseModel):
    """Send a message request."""
    receiver_id: int
    content: str


class MessageOut(BaseModel):
    """Message response."""
    id: int
    sender_id: int
    receiver_id: int
    sender_username: str = ""
    receiver_username: str = ""
    content: str
    is_read: bool
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ConversationOut(BaseModel):
    """Conversation list item."""
    partner_id: int
    partner_username: str
    last_message_id: int
    last_message_content: str
    last_message_at: Optional[datetime] = None
    unread_count: int = 0

    model_config = {"from_attributes": True}
