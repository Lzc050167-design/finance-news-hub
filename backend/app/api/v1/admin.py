import math
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from sqlalchemy.orm import selectinload

from app.core.cache import get_redis
from app.core.database import get_db, escape_like
from app.core.deps import get_current_user, require_role
from app.core.exceptions import BadRequestException, NotFoundException
from app.core.logging import logger
from app.core.rate_limit import translate_limiter, agent_limiter, login_limiter
from app.models.comment import Comment
from app.models.crawl_task import CrawlTask
from app.models.follow import Follow
from app.models.message import Message
from app.models.news import News
from app.models.source import Source
from app.models.user import User
from app.repositories.news_repo import NewsRepository
from app.repositories.source_repo import SourceRepository
from app.schemas.auth import UserOut
from app.schemas.common import MessageResponse
from app.schemas.news import NewsListItem, PaginatedResponse
from app.schemas.source import SourceCreate, SourceOut, SourceUpdate
from app.services.collection import CollectionService

router = APIRouter(prefix="/api/v1/admin")


# ------------------------------------------------------------------
# Admin auth helper
# ------------------------------------------------------------------
require_admin = require_role("admin")


# ------------------------------------------------------------------
# User management
# ------------------------------------------------------------------


@router.get("/users", response_model=PaginatedResponse)
async def admin_list_users(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: Optional[str] = Query(default=None),
    role_filter: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """List all users with pagination (admin only)."""
    base_query = select(User)
    count_query = select(func.count(User.id))

    if keyword:
        escaped_kw = escape_like(keyword)
        kw_filter = (
            User.username.ilike(f"%{escaped_kw}%", escape="\\")
            | User.email.ilike(f"%{escaped_kw}%", escape="\\")
        )
        base_query = base_query.where(kw_filter)
        count_query = count_query.where(kw_filter)

    if role_filter:
        base_query = base_query.where(User.role == role_filter)
        count_query = count_query.where(User.role == role_filter)

    if status_filter is not None:
        is_active = status_filter == "active"
        base_query = base_query.where(User.is_active == is_active)
        count_query = count_query.where(User.is_active == is_active)

    base_query = base_query.order_by(User.created_at.desc())
    offset = (page - 1) * page_size
    base_query = base_query.offset(offset).limit(page_size)

    result = await session.execute(base_query)
    users = list(result.scalars().all())

    count_result = await session.execute(count_query)
    total = count_result.scalar_one()
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    items = [
        UserOut(
            id=u.id,
            username=u.username,
            email=u.email,
            role=u.role,
            is_active=u.is_active,
            created_at=u.created_at,
        )
        for u in users
    ]

    logger.info(f"Admin: listed users page={page}, total={total}")
    return PaginatedResponse(
        items=items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.put("/users/{user_id}/ban", response_model=UserOut)
async def admin_ban_user(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Ban a user (set is_active=False) (admin only)."""
    stmt = select(User).where(User.id == user_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise NotFoundException(f"User with id={user_id} not found")

    if user.role == "admin":
        raise BadRequestException("Cannot ban an admin user")

    user.is_active = False
    await session.commit()
    await session.refresh(user)

    logger.info(f"Admin: banned user id={user_id} ({user.username})")
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


@router.put("/users/{user_id}/unban", response_model=UserOut)
async def admin_unban_user(
    user_id: int,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Unban a user (set is_active=True) (admin only)."""
    stmt = select(User).where(User.id == user_id)
    result = await session.execute(stmt)
    user = result.scalar_one_or_none()

    if user is None:
        raise NotFoundException(f"User with id={user_id} not found")

    user.is_active = True
    await session.commit()
    await session.refresh(user)

    logger.info(f"Admin: unbanned user id={user_id} ({user.username})")
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


# ------------------------------------------------------------------
# News management
# ------------------------------------------------------------------


@router.get("/news", response_model=PaginatedResponse)
async def admin_list_news(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None),
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """List all news articles including non-published ones (admin only)."""
    base_query = (
        select(News)
        .join(News.source)
        .outerjoin(News.category)
        .options(
            selectinload(News.source),
            selectinload(News.category),
        )
    )
    count_query = (
        select(func.count(News.id))
        .join(News.source)
        .outerjoin(News.category)
    )

    if status_filter:
        base_query = base_query.where(News.status == status_filter)
        count_query = count_query.where(News.status == status_filter)

    if keyword:
        escaped_kw = escape_like(keyword)
        kw_filter = (
            News.title.ilike(f"%{escaped_kw}%", escape="\\")
            | News.summary.ilike(f"%{escaped_kw}%", escape="\\")
        )
        base_query = base_query.where(kw_filter)
        count_query = count_query.where(kw_filter)

    base_query = base_query.order_by(News.created_at.desc())
    offset = (page - 1) * page_size
    base_query = base_query.offset(offset).limit(page_size)

    result = await session.execute(base_query)
    items = list(result.scalars().all())

    count_result = await session.execute(count_query)
    total = count_result.scalar_one()
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    response_items = [
        NewsListItem(
            id=n.id,
            title=n.title,
            summary=n.summary,
            source_name=n.source.name if n.source else "",
            source_id=n.source_id,
            category_slug=n.category.slug if n.category else None,
            category_name=n.category.name if n.category else None,
            author=n.author,
            published_at=n.published_at,
            original_url=n.original_url,
            image_url=n.image_url,
            status=n.status,
        )
        for n in items
    ]

    logger.info(f"Admin: listed news page={page}, total={total}")
    return PaginatedResponse(
        items=response_items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )


@router.put("/news/{news_id}/status", response_model=NewsListItem)
async def admin_update_news_status(
    news_id: int,
    status: str = Query(..., pattern="^(published|archived|removed)$"),
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Change news status: published / archived / removed (admin only)."""
    news = await NewsRepository.get_by_id(session, news_id)
    if news is None:
        raise NotFoundException(f"News article with id={news_id} not found")

    news.status = status
    await session.commit()
    await session.refresh(news)

    logger.info(f"Admin: set news id={news_id} status to '{status}'")
    return NewsListItem(
        id=news.id,
        title=news.title,
        summary=news.summary,
        source_name=news.source.name if news.source else "",
        source_id=news.source_id,
        category_slug=news.category.slug if news.category else None,
        category_name=news.category.name if news.category else None,
        author=news.author,
        published_at=news.published_at,
        original_url=news.original_url,
        image_url=news.image_url,
        status=news.status,
    )


# ------------------------------------------------------------------
# Source management (add admin auth)
# ------------------------------------------------------------------


@router.get("/sources", response_model=list[SourceOut])
async def list_all_sources(
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """List all sources including disabled ones (admin only)."""
    sources = await SourceRepository.get_all(session)
    logger.info(f"Admin: listed {len(sources)} sources")
    return sources


@router.post("/sources", response_model=SourceOut, status_code=201)
async def create_source(
    data: SourceCreate,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Create a new news source (admin only)."""
    source = await SourceRepository.create(session, data)
    logger.info(f"Admin: created source '{source.name}' (id={source.id})")
    return source


@router.put("/sources/{source_id}", response_model=SourceOut)
async def update_source(
    source_id: int,
    data: SourceUpdate,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Update an existing news source (admin only)."""
    source = await SourceRepository.get_by_id(session, source_id)
    if source is None:
        raise NotFoundException(f"Source with id={source_id} not found")

    source = await SourceRepository.update(session, source, data)
    logger.info(f"Admin: updated source id={source_id}")
    return source


@router.post("/sources/{source_id}/run", response_model=MessageResponse)
async def run_source_collection(
    source_id: int,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Trigger manual collection for a source (admin only)."""
    source = await SourceRepository.get_by_id(session, source_id)
    if source is None:
        raise NotFoundException(f"Source with id={source_id} not found")

    logger.info(f"Admin: triggered collection for source id={source_id} ({source.name})")
    background_tasks.add_task(CollectionService.run_collection, source_id)

    return MessageResponse(message=f"Collection started for '{source.name}'")


# ------------------------------------------------------------------
# Crawl tasks (add admin auth)
# ------------------------------------------------------------------


@router.get("/crawl-tasks")
async def list_crawl_tasks(
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """List all crawl tasks ordered by creation time (admin only)."""
    query = select(CrawlTask).order_by(CrawlTask.created_at.desc())
    result = await session.execute(query)
    tasks = result.scalars().all()

    task_list = []
    for task in tasks:
        task_list.append({
            "id": task.id,
            "source_id": task.source_id,
            "task_name": task.task_name,
            "status": task.status,
            "started_at": task.started_at,
            "finished_at": task.finished_at,
            "total_fetched": task.total_fetched,
            "total_new": task.total_new,
            "total_duplicate": task.total_duplicate,
            "total_failed": task.total_failed,
            "error_message": task.error_message,
            "created_at": task.created_at,
        })

    logger.info(f"Admin: listed {len(task_list)} crawl tasks")
    return task_list


@router.get("/crawl-tasks/{task_id}")
async def get_crawl_task(
    task_id: int,
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Get a single crawl task by ID (admin only)."""
    query = select(CrawlTask).where(CrawlTask.id == task_id)
    result = await session.execute(query)
    task = result.scalar_one_or_none()

    if task is None:
        raise NotFoundException(f"Crawl task with id={task_id} not found")

    logger.info(f"Admin: fetched crawl task id={task_id}")
    return {
        "id": task.id,
        "source_id": task.source_id,
        "task_name": task.task_name,
        "status": task.status,
        "started_at": task.started_at,
        "finished_at": task.finished_at,
        "total_fetched": task.total_fetched,
        "total_new": task.total_new,
        "total_duplicate": task.total_duplicate,
        "total_failed": task.total_failed,
        "error_message": task.error_message,
        "created_at": task.created_at,
    }


# ------------------------------------------------------------------
# System monitoring / stats
# ------------------------------------------------------------------


@router.get("/stats")
async def system_stats(
    session: AsyncSession = Depends(get_db),
    _admin: User = Depends(require_admin),
):
    """Return system-wide statistics for monitoring (admin only)."""
    # Database counts
    news_count = (await session.execute(select(func.count(News.id)))).scalar_one()
    published_count = (
        await session.execute(
            select(func.count(News.id)).where(News.status == "published")
        )
    ).scalar_one()
    user_count = (await session.execute(select(func.count(User.id)))).scalar_one()
    comment_count = (await session.execute(select(func.count(Comment.id)))).scalar_one()
    follow_count = (await session.execute(select(func.count(Follow.id)))).scalar_one()
    message_count = (await session.execute(select(func.count(Message.id)))).scalar_one()
    source_count = (
        await session.execute(
            select(func.count(Source.id)).where(Source.enabled == True)
        )
    ).scalar_one()

    # Redis status
    redis_info = {"connected": False, "key_count": 0, "info": None}
    try:
        r = await get_redis()
        if r is not None:
            info = await r.info("keyspace")
            db_info = await r.info("clients")
            key_count = await r.dbsize()
            redis_info = {
                "connected": True,
                "key_count": key_count,
                "connected_clients": db_info.get("connected_clients", 0),
            }
    except Exception as exc:
        redis_info["error"] = str(exc)

    # Rate limiter summaries
    login_locked_ips = await login_limiter.locked_count()

    logger.info("Admin: fetched system stats")
    return {
        "database": {
            "total_news": news_count,
            "published_news": published_count,
            "total_users": user_count,
            "total_comments": comment_count,
            "total_follows": follow_count,
            "total_messages": message_count,
            "active_sources": source_count,
        },
        "redis": redis_info,
        "rate_limiting": {
            "login_locked_ips": login_locked_ips,
            "translate_limiter_window": f"{translate_limiter.max_tokens}/{translate_limiter.window_seconds}s",
            "agent_limiter_window": f"{agent_limiter.max_tokens}/{agent_limiter.window_seconds}s",
        },
    }
