"""Tests for comment API endpoints."""

from datetime import datetime, timezone

import pytest
from httpx import AsyncClient

from app.models.category import Category
from app.models.comment import Comment
from app.models.news import News
from app.models.source import Source
from tests.conftest import TestSessionLocal, auth_headers, register_and_login


async def _seed_news_for_comments() -> int:
    """Insert test source, category, and a news article. Returns news ID."""
    async with TestSessionLocal() as session:
        source = Source(name="CommentSource", source_type="rss", base_url="https://example.com", enabled=True)
        session.add(source)
        await session.flush()

        cat = Category(name="Policy", slug="policy", description="Policy news")
        session.add(cat)
        await session.flush()

        news = News(
            source_id=source.id,
            category_id=cat.id,
            title="Commentable Article",
            summary="An article for testing comments",
            content="<p>Full content</p>",
            original_url="https://example.com/commentable",
            published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            language="en",
            content_hash="commenthash",
            status="published",
        )
        session.add(news)
        await session.commit()
        await session.refresh(news)
        return news.id


@pytest.mark.asyncio
async def test_create_comment_requires_auth(client: AsyncClient):
    news_id = await _seed_news_for_comments()
    resp = await client.post(f"/api/v1/news/{news_id}/comments", json={"content": "Hello"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_create_and_list_comments(client: AsyncClient):
    news_id = await _seed_news_for_comments()
    token = await register_and_login(client)

    # Create comment
    resp = await client.post(
        f"/api/v1/news/{news_id}/comments",
        json={"content": "Great article!"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    comment = resp.json()
    assert comment["content"] == "Great article!"
    assert comment["status"] == "approved"

    resp = await client.get(f"/api/v1/news/{news_id}/comments")
    assert resp.status_code == 200
    assert [row["id"] for row in resp.json()] == [comment["id"]]

    async with TestSessionLocal() as session:
        stored = await session.get(Comment, comment["id"])
        stored.status = "pending"
        await session.commit()
    resp = await client.get(f"/api/v1/news/{news_id}/comments")
    assert resp.status_code == 200
    assert resp.json() == []


@pytest.mark.asyncio
async def test_delete_own_comment(client: AsyncClient):
    news_id = await _seed_news_for_comments()
    token = await register_and_login(client)

    resp = await client.post(
        f"/api/v1/news/{news_id}/comments",
        json={"content": "My comment"},
        headers=auth_headers(token),
    )
    comment_id = resp.json()["id"]

    # Delete own comment
    resp = await client.delete(
        f"/api/v1/comments/{comment_id}",
        headers=auth_headers(token),
    )
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_empty_content_rejected(client: AsyncClient):
    news_id = await _seed_news_for_comments()
    token = await register_and_login(client)

    resp = await client.post(
        f"/api/v1/news/{news_id}/comments",
        json={"content": ""},
        headers=auth_headers(token),
    )
    assert resp.status_code == 422
