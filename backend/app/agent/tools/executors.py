"""Tool execution implementations for the News Agent.

Each function receives parsed arguments and an AsyncSession, and returns
a dict that will be serialised back to the LLM as the tool result."""

import json
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.logging import logger
from app.models.news import News
from app.models.source import Source


async def search_local_news(
    session: AsyncSession,
    keyword: str | None = None,
    category: str | None = None,
    days: int = 7,
    limit: int = 10,
) -> dict[str, Any]:
    """Search the local news database."""
    limit = min(limit, 20)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)

    stmt = (
        select(News)
        .join(News.source)
        .outerjoin(News.category)
        .options(selectinload(News.source), selectinload(News.category))
        .where(News.status == "published", News.published_at >= cutoff)
    )

    if keyword:
        pattern = f"%{keyword}%"
        stmt = stmt.where(
            or_(News.title.ilike(pattern), News.summary.ilike(pattern))
        )

    if category:
        stmt = stmt.where(News.category.has(slug=category))

    stmt = stmt.order_by(News.published_at.desc()).limit(limit)

    result = await session.execute(stmt)
    items = result.scalars().all()

    articles = []
    for news in items:
        articles.append({
            "id": news.id,
            "title": news.title,
            "summary": (news.summary or "")[:300],
            "source": news.source.name if news.source else "",
            "category": news.category.name if news.category else "",
            "published_at": news.published_at.isoformat() if news.published_at else "",
            "url": news.original_url or "",
        })

    logger.info("search_local_news: keyword={}, category={}, found={}", keyword, category, len(articles))
    return {"articles": articles, "count": len(articles)}


async def get_latest_news(
    session: AsyncSession,
    category: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Get the most recent news headlines."""
    limit = min(limit, 15)

    stmt = (
        select(News)
        .join(News.source)
        .outerjoin(News.category)
        .options(selectinload(News.source), selectinload(News.category))
        .where(News.status == "published")
    )

    if category:
        stmt = stmt.where(News.category.has(slug=category))

    stmt = stmt.order_by(News.published_at.desc()).limit(limit)

    result = await session.execute(stmt)
    items = result.scalars().all()

    headlines = []
    for news in items:
        headlines.append({
            "id": news.id,
            "title": news.title,
            "source": news.source.name if news.source else "",
            "published_at": news.published_at.isoformat() if news.published_at else "",
            "url": news.original_url or "",
        })

    logger.info("get_latest_news: category={}, found={}", category, len(headlines))
    return {"headlines": headlines, "count": len(headlines)}


async def get_news_sources(
    session: AsyncSession,
) -> dict[str, Any]:
    """List all available news sources."""
    stmt = select(Source).where(Source.enabled == True).order_by(Source.name)
    result = await session.execute(stmt)
    sources = result.scalars().all()

    source_list = []
    for s in sources:
        source_list.append({
            "name": s.name,
            "type": s.source_type,
            "url": s.base_url or "",
        })

    return {"sources": source_list, "count": len(source_list)}


async def web_search(
    session: AsyncSession,
    query: str,
    limit: int = 5,
) -> dict[str, Any]:
    """Search the web for real-time information using the configured search provider."""
    limit = min(limit, 10)

    if not settings.WEB_SEARCH_API_KEY:
        logger.warning("web_search: WEB_SEARCH_API_KEY not configured")
        return {
            "error": "Web search is not configured. Please contact the administrator to set up WEB_SEARCH_API_KEY.",
            "results": [],
        }

    provider = settings.WEB_SEARCH_PROVIDER.lower() or "serpapi"

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            if provider == "serpapi":
                # SerpAPI (Google Search)
                resp = await client.get(
                    "https://serpapi.com/search.json",
                    params={
                        "q": query,
                        "api_key": settings.WEB_SEARCH_API_KEY,
                        "num": limit,
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                results = []
                for item in data.get("organic_results", [])[:limit]:
                    results.append({
                        "title": item.get("title", ""),
                        "url": item.get("link", ""),
                        "snippet": item.get("snippet", ""),
                    })
                return {"results": results, "count": len(results)}

            elif provider == "bing":
                # Bing Web Search
                resp = await client.get(
                    "https://api.bing.microsoft.com/v7.0/search",
                    headers={"Ocp-Apim-Subscription-Key": settings.WEB_SEARCH_API_KEY},
                    params={"q": query, "count": limit},
                )
                resp.raise_for_status()
                data = resp.json()
                results = []
                for item in data.get("webPages", {}).get("value", [])[:limit]:
                    results.append({
                        "title": item.get("name", ""),
                        "url": item.get("url", ""),
                        "snippet": item.get("snippet", ""),
                    })
                return {"results": results, "count": len(results)}

            else:
                return {
                    "error": f"Unknown search provider: {provider}",
                    "results": [],
                }

    except httpx.TimeoutException:
        logger.warning("web_search: timeout for query={}", query)
        return {"error": "Search request timed out. Please try again.", "results": []}
    except httpx.HTTPStatusError as exc:
        logger.warning("web_search: HTTP {} for query={}", exc.response.status_code, query)
        return {"error": f"Search API returned error {exc.response.status_code}", "results": []}
    except Exception as exc:
        logger.error("web_search: unexpected error for query={}: {}", query, exc)
        return {"error": f"Search failed: {str(exc)}", "results": []}


# Registry mapping tool names to executor functions
TOOL_EXECUTORS: dict[str, Any] = {
    "search_local_news": search_local_news,
    "get_latest_news": get_latest_news,
    "get_news_sources": get_news_sources,
    "web_search": web_search,
}

