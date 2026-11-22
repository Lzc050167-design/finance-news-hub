"""Tests for news API endpoints."""

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.category import Category
from app.models.news import News
from app.models.source import Source
from tests.conftest import TestSessionLocal


async def _seed_news():
    """Insert test source, category, and news articles."""
    async with TestSessionLocal() as session:
        source = Source(name="TestSource", source_type="rss", base_url="https://example.com", enabled=True)
        session.add(source)
        await session.flush()

        cat = Category(name="Macro", slug="macro", description="Macroeconomics")
        session.add(cat)
        await session.flush()

        for i in range(5):
            news = News(
                source_id=source.id,
                category_id=cat.id,
                title=f"Test News Article {i + 1}",
                summary=f"Summary of article {i + 1}",
                content=f"<p>Content of article {i + 1}</p>",
                original_url=f"https://example.com/article-{i + 1}",
                published_at=datetime(2026, 1, i + 1, tzinfo=timezone.utc),
                language="en",
                content_hash=f"hash{i}",
                status="published",
            )
            session.add(news)
        await session.commit()


@pytest.mark.asyncio
async def test_list_news(client: AsyncClient):
    await _seed_news()
    resp = await client.get("/api/v1/news")
    assert resp.status_code == 200
    data = resp.json()
    assert "items" in data
    assert len(data["items"]) == 5
    assert data["total"] == 5


@pytest.mark.asyncio
async def test_list_news_pagination(client: AsyncClient):
    await _seed_news()
    resp = await client.get("/api/v1/news", params={"page": 1, "page_size": 2})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 2
    assert data["total"] == 5


@pytest.mark.asyncio
async def test_list_news_keyword_filter(client: AsyncClient):
    await _seed_news()
    resp = await client.get("/api/v1/news", params={"keyword": "Article 3"})
    assert resp.status_code == 200
    data = resp.json()
    assert len(data["items"]) == 1
    assert "Article 3" in data["items"][0]["title"]


@pytest.mark.asyncio
async def test_get_news_detail(client: AsyncClient):
    await _seed_news()
    # First get list to find an ID
    list_resp = await client.get("/api/v1/news")
    news_id = list_resp.json()["items"][0]["id"]

    resp = await client.get(f"/api/v1/news/{news_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["id"] == news_id
    assert "title" in data
    assert "source_name" in data


@pytest.mark.asyncio
@pytest.mark.parametrize(('body', 'summary', 'expected_summary'), [
    ('<p>$$/$/$</p>', '', None),
    ('<span hidden>Hidden article content must not be shown.</span>', '真实来源摘要，报道已在来源网站发布。', '真实来源摘要，报道已在来源网站发布。'),
    ('', 'The Investing Club holds its "Morning Meeting" every weekday at 10:20 a.m. ET.', None),
    ('<p>This source summary is not the full article.</p>', 'This source summary is not the full article.', 'This source summary is not the full article.'),
])
async def test_news_detail_hides_unusable_or_summary_only_body(client, db_session, body, summary, expected_summary):
    source = Source(name="QualitySource", source_type="rss", base_url="https://example.com", enabled=True)
    db_session.add(source)
    await db_session.flush()
    news = News(source_id=source.id, title="Quality check", content=body, summary=summary, status="published")
    db_session.add(news)
    await db_session.commit()
    resp = await client.get(f"/api/v1/news/{news.id}")
    assert resp.status_code == 200
    assert resp.json()["content"] is None
    assert resp.json()["summary"] == expected_summary


@pytest.mark.asyncio
async def test_get_news_not_found(client: AsyncClient):
    resp = await client.get("/api/v1/news/99999")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_categories(client: AsyncClient):
    await _seed_news()
    resp = await client.get("/api/v1/categories")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["name"] == "Macro"


@pytest.mark.asyncio
async def test_list_sources(client: AsyncClient):
    await _seed_news()
    resp = await client.get("/api/v1/sources")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) >= 1
    assert data[0]["name"] == "TestSource"
