"""Recommendation service: track views and generate personalized news recommendations."""
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.logging import logger
from app.models.comment import Comment
from app.models.news import News
from app.models.news_view import NewsView


# Weights for preference scoring
VIEW_WEIGHT = 1.0
COMMENT_WEIGHT = 2.0
# Dedup window: don't record the same user+news within this period
DEDUP_MINUTES = 5
# How many days of history to consider
HISTORY_DAYS = 30
# Time decay: half-life in days (score halves every DECAY_HALF_LIFE days)
DECAY_HALF_LIFE = 7
# Maximum number of viewed IDs to load into memory
MAX_VIEWED_IDS = 500


async def record_view(session: AsyncSession, user_id: int, news_id: int) -> bool:
    """Record a user viewing a news article. Returns True if a new view was recorded."""
    # Dedup: check if user viewed this news recently
    cutoff = datetime.now() - timedelta(minutes=DEDUP_MINUTES)
    dedup_check = await session.execute(
        select(NewsView.id).where(
            NewsView.user_id == user_id,
            NewsView.news_id == news_id,
            NewsView.viewed_at >= cutoff,
        )
    )
    if dedup_check.scalar_one_or_none() is not None:
        return False

    view = NewsView(user_id=user_id, news_id=news_id)
    session.add(view)
    await session.commit()
    logger.info("Recorded view: user={}, news={}", user_id, news_id)
    return True


def _time_decay_factor(viewed_at: datetime, now: datetime) -> float:
    """Calculate time decay factor using exponential decay.

    Score halves every DECAY_HALF_LIFE days.
    """
    days_ago = (now - viewed_at).total_seconds() / 86400
    if days_ago < 0:
        days_ago = 0
    return 0.5 ** (days_ago / DECAY_HALF_LIFE)


async def get_user_preferences(
    session: AsyncSession, user_id: int, top_n: int = 3
) -> list[tuple[int, float]]:
    """Compute user's category preferences from views + comments with time decay.

    Returns list of (category_id, score) sorted by score descending.
    """
    cutoff = datetime.now() - timedelta(days=HISTORY_DAYS)
    now = datetime.now()

    # --- View scores per category with time decay ---
    view_stmt = (
        select(
            News.category_id,
            NewsView.viewed_at,
        )
        .join(NewsView, NewsView.news_id == News.id)
        .where(
            NewsView.user_id == user_id,
            NewsView.viewed_at >= cutoff,
            News.category_id.isnot(None),
        )
    )
    view_result = await session.execute(view_stmt)
    view_rows = view_result.all()

    # Aggregate with time decay
    view_scores: dict[int, float] = {}
    for row in view_rows:
        cat_id = row.category_id
        decay = _time_decay_factor(row.viewed_at, now)
        view_scores[cat_id] = view_scores.get(cat_id, 0) + decay * VIEW_WEIGHT

    # --- Comment scores per category with time decay ---
    comment_stmt = (
        select(
            News.category_id,
            Comment.created_at,
        )
        .join(Comment, Comment.news_id == News.id)
        .where(
            Comment.user_id == user_id,
            Comment.created_at >= cutoff,
            News.category_id.isnot(None),
        )
    )
    comment_result = await session.execute(comment_stmt)
    comment_rows = comment_result.all()

    # Aggregate with time decay
    comment_scores: dict[int, float] = {}
    for row in comment_rows:
        cat_id = row.category_id
        decay = _time_decay_factor(row.created_at, now)
        comment_scores[cat_id] = comment_scores.get(cat_id, 0) + decay * COMMENT_WEIGHT

    # --- Combine scores ---
    all_categories = set(view_scores.keys()) | set(comment_scores.keys())
    scores = []
    for cat_id in all_categories:
        score = view_scores.get(cat_id, 0) + comment_scores.get(cat_id, 0)
        if score > 0:
            scores.append((cat_id, score))

    scores.sort(key=lambda x: x[1], reverse=True)
    return scores[:top_n]


async def _get_viewed_ids(session: AsyncSession, user_id: int, limit: int = MAX_VIEWED_IDS) -> set[int]:
    """Get recent viewed news IDs for a user, limited to prevent memory issues."""
    cutoff = datetime.now() - timedelta(days=HISTORY_DAYS)
    stmt = (
        select(NewsView.news_id)
        .where(
            NewsView.user_id == user_id,
            NewsView.viewed_at >= cutoff,
        )
        .order_by(NewsView.viewed_at.desc())
        .limit(limit)
    )
    result = await session.execute(stmt)
    return {row[0] for row in result.all()}


async def get_recommendations(
    session: AsyncSession,
    user_id: int,
    limit: int = 10,
) -> list[News]:
    """Get personalized news recommendations for a user.

    Algorithm:
    1. Compute user's preferred categories from views + comments (with time decay)
    2. Fetch recent published news from those categories
    3. Exclude already-viewed articles (limited to recent MAX_VIEWED_IDS)
    4. Sort by published_at descending
    """
    preferences = await get_user_preferences(session, user_id, top_n=3)

    if not preferences:
        # No preferences yet — return latest published news
        return await _get_latest_news(session, user_id, limit)

    preferred_cat_ids = [cat_id for cat_id, _ in preferences]

    # Get IDs of news the user has already viewed (limited)
    viewed_ids = await _get_viewed_ids(session, user_id)

    # Fetch recent news from preferred categories
    query = (
        select(News)
        .where(
            News.status == "published",
            News.category_id.in_(preferred_cat_ids),
        )
        .options(
            selectinload(News.source),
            selectinload(News.category),
        )
        .order_by(News.published_at.desc())
        .limit(limit * 3)  # fetch extra to filter out viewed
    )
    result = await session.execute(query)
    candidates = list(result.scalars().all())

    # Filter out already-viewed
    recommendations = [n for n in candidates if n.id not in viewed_ids][:limit]

    # If not enough, fill with latest news from non-preferred categories
    if len(recommendations) < limit:
        remaining = limit - len(recommendations)
        exclude_ids = viewed_ids | {n.id for n in recommendations}
        fill_query = (
            select(News)
            .where(
                News.status == "published",
                ~News.id.in_(exclude_ids) if exclude_ids else True,
            )
            .options(
                selectinload(News.source),
                selectinload(News.category),
            )
            .order_by(News.published_at.desc())
            .limit(remaining)
        )
        fill_result = await session.execute(fill_query)
        fill_news = list(fill_result.scalars().all())
        recommendations.extend(fill_news)

    return recommendations


async def _get_latest_news(
    session: AsyncSession, user_id: int, limit: int
) -> list[News]:
    """Fallback: return latest published news, excluding already-viewed."""
    viewed_ids = await _get_viewed_ids(session, user_id)

    query = (
        select(News)
        .where(News.status == "published")
        .options(
            selectinload(News.source),
            selectinload(News.category),
        )
        .order_by(News.published_at.desc())
        .limit(limit * 2)
    )
    result = await session.execute(query)
    all_news = list(result.scalars().all())

    # Prefer unviewed, but if not enough, include viewed ones too
    unviewed = [n for n in all_news if n.id not in viewed_ids]
    if len(unviewed) >= limit:
        return unviewed[:limit]
    return all_news[:limit]
