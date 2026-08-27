"""Recommendation API: record views and get personalized recommendations."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cache import cache_get, cache_set, recommendations_key
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.logging import logger
from app.models.user import User
from app.schemas.news import NewsListItem
from app.services import recommendation_service as rec_service

router = APIRouter(prefix="/api/v1", tags=["recommendations"])


@router.post("/news/{news_id}/view")
async def record_news_view(
    news_id: int,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record that the current user viewed a news article.

    Returns {"recorded": true} if a new view was saved,
    or {"recorded": false} if it was a duplicate within the dedup window.
    """
    recorded = await rec_service.record_view(session, current_user.id, news_id)
    # Invalidate user's recommendation cache since they viewed new content
    if recorded:
        from app.core.cache import cache_delete_pattern
        await cache_delete_pattern(f"rec:user:{current_user.id}:*")
    return {"recorded": recorded}


@router.get("/news/recommended", response_model=list[NewsListItem])
async def get_recommended_news(
    limit: int = Query(default=10, ge=1, le=50),
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get personalized news recommendations for the current user.

    The algorithm combines the user's browsing history and comment activity
    to determine preferred categories, then recommends recent articles from
    those categories that the user hasn't read yet.
    """
    # Check cache first
    cache_key = recommendations_key(current_user.id, limit)
    cached = await cache_get(cache_key)
    if cached is not None:
        logger.debug("Recommendations cache hit for user={}", current_user.id)
        return [NewsListItem(**item) for item in cached]

    recommendations = await rec_service.get_recommendations(
        session, current_user.id, limit=limit
    )

    items = []
    for news in recommendations:
        item = NewsListItem(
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
        items.append(item)

    # Cache for 5 minutes
    cache_data = [item.model_dump(mode="json") for item in items]
    await cache_set(cache_key, cache_data, ttl_seconds=300)

    logger.info(
        "Recommended {} news for user={}",
        len(items),
        current_user.username,
    )
    return items
