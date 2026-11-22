import math
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.cleaner import NewsCleaner
from app.core.database import get_db
from app.core.deps import get_current_user
from app.core.exceptions import AppException, BadRequestException, NotFoundException
from app.core.logging import logger
from app.core.rate_limit import translate_limiter, require_rate_limit
from app.core.cache import cache_get, cache_set, news_list_key
from app.models.news import News
from app.models.user import User
from app.repositories.news_repo import NewsRepository
from app.schemas.common import ErrorResponse
from app.schemas.news import NewsDetail, NewsListItem, NewsListQuery, PaginatedResponse
from app.services.translator import translate_article

router = APIRouter(prefix="/api/v1")

LANGUAGE_MAP = {
    "zh": "Chinese",
    "en": "English",
    "ja": "Japanese",
    "ko": "Korean",
    "fr": "French",
    "de": "German",
    "es": "Spanish",
}


class TranslateRequest(BaseModel):
    target_language: str


@router.get("/news", response_model=PaginatedResponse)
async def list_news(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    source_id: Optional[int] = Query(default=None),
    start_date: Optional[datetime] = Query(default=None),
    end_date: Optional[datetime] = Query(default=None),
    sort: str = Query(default="published_desc", pattern="^(published_desc|published_asc)$"),
    session: AsyncSession = Depends(get_db),
):
    """Get paginated list of published news articles."""
    if start_date and end_date and start_date >= end_date:
        raise BadRequestException("start_date must be before end_date")

    # Cache the default first-page listing (most accessed)
    use_cache = (page == 1 and not keyword and not start_date and not end_date)
    if use_cache:
        ck = news_list_key(page, page_size, category, source_id, sort)
        cached = await cache_get(ck)
        if cached is not None:
            logger.debug("News list cache hit: page={}, cat={}", page, category)
            return PaginatedResponse(**cached)

    query = NewsListQuery(
        page=page,
        page_size=page_size,
        keyword=keyword,
        category=category,
        source_id=source_id,
        start_date=start_date,
        end_date=end_date,
        sort=sort,
    )

    items, total = await NewsRepository.get_list(session, query)
    total_pages = math.ceil(total / page_size) if total > 0 else 0

    response_items = []
    for news in items:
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
        response_items.append(item)

    logger.info(f"Listed news: page={page}, total={total}")

    result = PaginatedResponse(
        items=response_items,
        page=page,
        page_size=page_size,
        total=total,
        total_pages=total_pages,
    )

    # Store in cache for 2 minutes
    if use_cache:
        cache_data = result.model_dump(mode="json")
        await cache_set(ck, cache_data, ttl_seconds=120)

    return result


@router.get("/news/{news_id}", response_model=NewsDetail)
async def get_news(
    news_id: int,
    session: AsyncSession = Depends(get_db),
):
    """Get a single news article by ID with comments."""
    news = await NewsRepository.get_by_id(session, news_id)

    if news is None or news.status != "published":
        raise NotFoundException(f"News article with id={news_id} not found")

    comments = await NewsRepository.get_approved_comments(session, news_id)
    summary = NewsCleaner.prepare_summary(news.summary) or None
    content = NewsCleaner.prepare_content(news.content) or None
    if content and NewsCleaner.clean_whitespace(NewsCleaner.clean_html(content)) == summary:
        content = None

    detail = NewsDetail(
        id=news.id,
        title=news.title,
        summary=summary,
        source_name=news.source.name if news.source else "",
        source_id=news.source_id,
        category_slug=news.category.slug if news.category else None,
        category_name=news.category.name if news.category else None,
        author=news.author,
        published_at=news.published_at,
        original_url=news.original_url,
        image_url=news.image_url,
        status=news.status,
        content=content,
        content_hash=news.content_hash,
        language=news.language,
        translation_count=news.translation_count,
        collected_at=news.collected_at,
        created_at=news.created_at,
        updated_at=news.updated_at,
    )

    logger.info(f"Fetched news detail: id={news_id}")

    return detail


@router.post("/news/{news_id}/translate")
async def translate_news(
    news_id: int,
    body: TranslateRequest,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_rate_limit(translate_limiter)),
):
    """Translate a news article's title and content to the target language using LLM."""
    target_lang = body.target_language.lower().strip()
    if target_lang not in LANGUAGE_MAP:
        raise BadRequestException(
            f"Unsupported language '{target_lang}'. Supported: {', '.join(LANGUAGE_MAP.keys())}"
        )

    news = await NewsRepository.get_by_id(session, news_id)
    if news is None:
        raise NotFoundException(f"News article with id={news_id} not found")

    if news.translation_count >= 5:
        raise BadRequestException(
            "This article has reached the maximum translation limit (5 times)"
        )

    lang_name = LANGUAGE_MAP[target_lang]
    original_title = news.title or ""
    original_content = NewsCleaner.prepare_content(news.content) or NewsCleaner.prepare_summary(news.summary)

    if not original_content:
        raise BadRequestException("This article has no content to translate")

    # Prompt injection is defused inside translate_article: every request wraps
    # the source text in <article> delimiters and instructs the model to treat
    # it as data, and strict JSON mode keeps the reply parseable.
    try:
        translated = await translate_article(original_title, original_content, lang_name)
    except Exception as exc:
        logger.error("Translation failed for news_id={}: {}", news_id, exc)
        raise AppException(503, "翻译服务暂时不可用，请稍后重试")

    translated_title = translated["title"]
    translated_content = translated["content"]

    # Atomic increment with limit check to prevent race condition
    from sqlalchemy import update as sa_update
    stmt = (
        sa_update(News)
        .where(News.id == news_id)
        .where(News.translation_count < 5)
        .values(translation_count=News.translation_count + 1)
    )
    result = await session.execute(stmt)
    if result.rowcount == 0:
        raise BadRequestException(
            "This article has reached the maximum translation limit (5 times)"
        )
    await session.flush()

    # Refresh to get updated count
    await session.refresh(news)

    logger.info("Translated news id={} to {} (count={})", news_id, target_lang, news.translation_count)

    return {
        "title": translated_title,
        "content": translated_content,
        "target_language": target_lang,
    }
