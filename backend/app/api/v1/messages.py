from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.logging import logger
from app.models.user import User
from app.repositories.message_repo import MessageRepository
from app.repositories.user_repo import UserRepository
from app.schemas.social import ConversationOut, MessageCreate, MessageOut

router = APIRouter(prefix="/api/v1/messages", tags=["messages"])


@router.post(
    "",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
async def send_message(
    data: MessageCreate,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Send a private message."""
    if current_user.id == data.receiver_id:
        raise BadRequestException("Cannot send message to yourself")

    receiver = await UserRepository.get_by_id(session, data.receiver_id)
    if receiver is None:
        raise NotFoundException(f"User with id={data.receiver_id} not found")

    content = data.content.strip()
    if not content:
        raise BadRequestException("Message content cannot be empty")

    message = await MessageRepository.send(
        session,
        sender_id=current_user.id,
        receiver_id=data.receiver_id,
        content=content,
    )
    await session.commit()

    return MessageOut(
        id=message.id,
        sender_id=message.sender_id,
        receiver_id=message.receiver_id,
        sender_username=current_user.username,
        receiver_username=receiver.username,
        content=message.content,
        is_read=message.is_read,
        created_at=message.created_at,
    )


@router.get(
    "",
    response_model=list[ConversationOut],
)
async def get_conversations(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get conversation list (latest message with each contact)."""
    conversations = await MessageRepository.get_conversations(
        session, current_user.id
    )
    result = []
    for conv in conversations:
        partner = conv["partner"]
        last_msg = conv["last_message"]
        result.append(
            ConversationOut(
                partner_id=partner.id,
                partner_username=partner.username,
                last_message_id=last_msg.id,
                last_message_content=last_msg.content,
                last_message_at=last_msg.created_at,
                unread_count=conv["unread_count"],
            )
        )
    return result


@router.get(
    "/unread/count",
)
async def get_unread_count(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get total unread message count."""
    count = await MessageRepository.get_unread_count(session, current_user.id)
    return {"count": count}


@router.get(
    "/{user_id}",
    response_model=list[MessageOut],
)
async def get_conversation(
    user_id: int,
    limit: int = 50,
    offset: int = 0,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get messages with a specific user."""
    messages = await MessageRepository.get_conversation(
        session, current_user.id, user_id, limit, offset
    )
    # Mark messages as read
    await MessageRepository.mark_as_read(session, current_user.id, user_id)
    await session.commit()

    result = []
    for msg in messages:
        result.append(
            MessageOut(
                id=msg.id,
                sender_id=msg.sender_id,
                receiver_id=msg.receiver_id,
                sender_username=msg.sender.username if msg.sender else "",
                receiver_username=msg.receiver.username if msg.receiver else "",
                content=msg.content,
                is_read=msg.is_read,
                created_at=msg.created_at,
            )
        )
    return result
