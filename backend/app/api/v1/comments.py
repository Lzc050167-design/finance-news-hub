from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.deps import get_current_user, require_role
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.logging import logger
from app.models.comment import Comment
from app.models.news import News
from app.models.user import User
from app.repositories.comment_repo import CommentRepository
from app.repositories.news_repo import NewsRepository
from app.schemas.comment import CommentCreate, CommentModerateRequest, CommentOut

router = APIRouter(prefix="/api/v1", tags=["comments"])


@router.post(
    "/news/{news_id}/comments",
    response_model=CommentOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    news_id: int,
    data: CommentCreate,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Post a comment on a news article. Requires authentication."""
    news = await NewsRepository.get_by_id(session, news_id)
    if news is None:
        raise NotFoundException(f"News article with id={news_id} not found")

    # Sanitize: strip leading/trailing whitespace
    content = data.content.strip()
    if not content:
        raise BadRequestException("Comment content cannot be empty")

    # Validate parent_id if provided (for replies)
    parent_id = data.parent_id
    if parent_id is not None:
        parent = await CommentRepository.get_by_id(session, parent_id)
        if parent is None or parent.news_id != news_id:
            raise BadRequestException("Invalid parent comment")

    comment = await CommentRepository.create(
        session,
        news_id=news_id,
        user_id=current_user.id,
        content=content,
        parent_id=parent_id,
    )
    await session.commit()

    # Build reply info
    reply_to_user_id = None
    reply_to_username = None
    if parent_id is not None and parent is not None:
        reply_to_user_id = parent.user_id
        reply_to_username = parent.user.username if parent.user else ""

    return CommentOut(
        id=comment.id,
        news_id=comment.news_id,
        user_id=comment.user_id,
        username=current_user.username,
        content=comment.content,
        status=comment.status,
        parent_id=parent_id,
        reply_to_user_id=reply_to_user_id,
        reply_to_username=reply_to_username,
        created_at=comment.created_at,
    )


@router.get(
    "/news/{news_id}/comments",
    response_model=list[CommentOut],
)
async def list_comments(
    news_id: int,
    session: AsyncSession = Depends(get_db),
):
    """List approved comments for a news article (public)."""
    comments = await CommentRepository.get_by_news(
        session, news_id, status_filter="approved"
    )
    result = []
    for c in comments:
        reply_to_user_id = None
        reply_to_username = None
        if c.parent_id is not None and c.parent is not None:
            reply_to_user_id = c.parent.user_id
            reply_to_username = c.parent.user.username if c.parent.user else ""
        result.append(
            CommentOut(
                id=c.id,
                news_id=c.news_id,
                user_id=c.user_id,
                username=c.user.username if c.user else "",
                content=c.content,
                status=c.status,
                parent_id=c.parent_id,
                reply_to_user_id=reply_to_user_id,
                reply_to_username=reply_to_username,
                created_at=c.created_at,
            )
        )
    return result


@router.delete(
    "/comments/{comment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_comment(
    comment_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete own comment. Users can only delete their own comments;
    admins can delete any comment."""
    comment = await CommentRepository.get_by_id(session, comment_id)
    if comment is None:
        raise NotFoundException(f"Comment with id={comment_id} not found")

    # Only the comment owner or an admin can delete
    if comment.user_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot delete another user's comment",
        )

    await CommentRepository.delete(session, comment)
    await session.commit()


# ------------------------------------------------------------------
# Admin comment moderation
# ------------------------------------------------------------------


@router.get(
    "/admin/comments",
    response_model=list[CommentOut],
)
async def admin_list_pending_comments(
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_role("admin")),
):
    """List all pending comments for moderation (admin only)."""
    comments = await CommentRepository.get_pending(session)
    return [
        CommentOut(
            id=c.id,
            news_id=c.news_id,
            user_id=c.user_id,
            username=c.user.username if c.user else "",
            content=c.content,
            status=c.status,
            created_at=c.created_at,
        )
        for c in comments
    ]


@router.put(
    "/admin/comments/{comment_id}",
    response_model=CommentOut,
)
async def admin_moderate_comment(
    comment_id: int,
    data: CommentModerateRequest,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_role("admin")),
):
    """Approve or reject a comment (admin only)."""
    comment = await CommentRepository.get_by_id(session, comment_id)
    if comment is None:
        raise NotFoundException(f"Comment with id={comment_id} not found")

    comment = await CommentRepository.update_status(
        session, comment, data.status
    )
    await session.commit()

    return CommentOut(
        id=comment.id,
        news_id=comment.news_id,
        user_id=comment.user_id,
        username=comment.user.username if comment.user else "",
        content=comment.content,
        status=comment.status,
        created_at=comment.created_at,
    )
