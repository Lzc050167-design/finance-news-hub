"""Workspace API contracts using the isolated SQLite test database."""
from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest

from app.models.category import Category
from app.models.news import News
from app.models.source import Source
from tests.conftest import auth_headers, register_and_login


@pytest.mark.asyncio
async def test_combined_filters_and_beijing_day_boundary(client, db_session):
    source = Source(name="Official", source_type="rss", enabled=True)
    other = Source(name="Other", source_type="rss", enabled=True)
    category = Category(name="AI", slug="ai")
    db_session.add_all([source, other, category])
    await db_session.flush()
    rows = [
        ("2026-09-13T15:59:59", source.id, "published"),
        ("2026-09-13T16:00:00", source.id, "published"),
        ("2026-09-13T20:00:00", source.id, "published"),
        ("2026-09-13T20:00:00", other.id, "published"),
        ("2026-09-13T20:00:00", source.id, "archived"),
    ]
    for index, (published, source_id, status) in enumerate(rows):
        db_session.add(News(title=f"AI investment {index}", content_hash=f"workspace-{index}",
            summary="Evidence", source_id=source_id, category_id=category.id,
            published_at=datetime.fromisoformat(published), status=status, language="en"))
    await db_session.commit()
    params = {"keyword": "AI", "category": "ai", "source_id": source.id,
              "start_date": "2026-09-13T16:00:00", "end_date": "2026-09-14T15:59:59.999",
              "sort": "published_asc", "page": 1, "page_size": 10}
    response = await client.get("/api/v1/news", params=params)
    assert response.status_code == 200
    assert [item["title"] for item in response.json()["items"]] == ["AI investment 1", "AI investment 2"]
    params["sort"] = "published_desc"
    response = await client.get("/api/v1/news", params=params)
    assert [item["title"] for item in response.json()["items"]] == ["AI investment 2", "AI investment 1"]


@pytest.mark.asyncio
async def test_agent_session_cannot_be_read_written_or_deleted_by_another_user(client):
    owner = await register_and_login(client, "owner", "owner@example.com")
    visitor = await register_and_login(client, "visitor", "visitor@example.com")
    created = await client.post("/api/v1/agent/sessions", json={"title": "Private"}, headers=auth_headers(owner))
    session_id = created.json()["id"]
    with patch("app.agent.service.AgentService.chat", new_callable=AsyncMock) as llm:
        history = await client.get(f"/api/v1/agent/sessions/{session_id}/messages", headers=auth_headers(visitor))
        chat = await client.post(f"/api/v1/agent/sessions/{session_id}/chat", json={"message": "Read private data"}, headers=auth_headers(visitor))
        deleted = await client.delete(f"/api/v1/agent/sessions/{session_id}", headers=auth_headers(visitor))
        assert [history.status_code, chat.status_code, deleted.status_code] == [404, 404, 404]
        llm.assert_not_awaited()
    assert (await client.get(f"/api/v1/agent/sessions/{session_id}/messages", headers=auth_headers(owner))).status_code == 200


@pytest.mark.asyncio
async def test_fixture_still_enforces_signup_limits_within_each_test(client):
    statuses = []
    for index in range(4):
        response = await client.post("/api/v1/auth/register", json={
            "username": f"limituser{index}", "email": f"limit{index}@example.com", "password": "testpass123",
        })
        statuses.append(response.status_code)
    assert statuses == [201, 201, 201, 429]

