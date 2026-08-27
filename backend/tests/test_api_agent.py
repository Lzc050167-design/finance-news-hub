"""Tests for agent API endpoints — session CRUD and chat."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.models.category import Category
from app.models.news import News
from app.models.source import Source
from tests.conftest import TestSessionLocal, auth_headers, register_and_login


async def _seed_news_for_agent():
    """Insert test data for agent tool calls."""
    async with TestSessionLocal() as session:
        source = Source(name="AgentSource", source_type="rss", base_url="https://example.com", enabled=True)
        session.add(source)
        await session.flush()

        cat = Category(name="Markets", slug="markets", description="Markets")
        session.add(cat)
        await session.flush()

        news = News(
            source_id=source.id,
            category_id=cat.id,
            title="Fed Raises Rates",
            summary="The Federal Reserve raised interest rates by 25bp",
            content="<p>Full content about Fed rates</p>",
            original_url="https://example.com/fed-rates",
            published_at=datetime(2026, 1, 15, tzinfo=timezone.utc),
            language="en",
            content_hash="fedhash",
            status="published",
        )
        session.add(news)
        await session.commit()


# ---------- Session CRUD ----------

@pytest.mark.asyncio
async def test_create_session(client: AsyncClient):
    token = await register_and_login(client)
    resp = await client.post(
        "/api/v1/agent/sessions",
        json={"title": "Test Chat"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["title"] == "Test Chat"
    assert "id" in data


@pytest.mark.asyncio
async def test_list_sessions(client: AsyncClient):
    token = await register_and_login(client)
    # Create two sessions
    await client.post("/api/v1/agent/sessions", json={"title": "Chat 1"}, headers=auth_headers(token))
    await client.post("/api/v1/agent/sessions", json={"title": "Chat 2"}, headers=auth_headers(token))

    resp = await client.get("/api/v1/agent/sessions", headers=auth_headers(token))
    assert resp.status_code == 200
    assert len(resp.json()) == 2


@pytest.mark.asyncio
async def test_delete_session(client: AsyncClient):
    token = await register_and_login(client)
    create_resp = await client.post(
        "/api/v1/agent/sessions",
        json={"title": "To Delete"},
        headers=auth_headers(token),
    )
    session_id = create_resp.json()["id"]

    resp = await client.delete(
        f"/api/v1/agent/sessions/{session_id}",
        headers=auth_headers(token),
    )
    assert resp.status_code == 204

    # Verify it's gone
    resp = await client.get(f"/api/v1/agent/sessions/{session_id}", headers=auth_headers(token))
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_session_requires_auth(client: AsyncClient):
    resp = await client.get("/api/v1/agent/sessions")
    assert resp.status_code == 401


# ---------- Chat ----------

@pytest.mark.asyncio
async def test_chat_with_mocked_llm(client: AsyncClient):
    """Test the chat endpoint with a mocked LLM response."""
    await _seed_news_for_agent()
    token = await register_and_login(client)

    # Create session
    create_resp = await client.post(
        "/api/v1/agent/sessions",
        json={"title": "LLM Test"},
        headers=auth_headers(token),
    )
    session_id = create_resp.json()["id"]

    # Mock the LLM call to return a simple text response (no tool calls)
    mock_llm_response = {
        "choices": [{
            "message": {
                "content": "根据数据库查询，最新的新闻是关于美联储加息的消息。",
                "role": "assistant",
            }
        }],
        "usage": {"total_tokens": 50},
    }

    with patch("app.agent.service.AgentService._call_llm", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = mock_llm_response

        resp = await client.post(
            f"/api/v1/agent/sessions/{session_id}/chat",
            json={"message": "最新的财经新闻是什么？"},
            headers=auth_headers(token),
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "message_id" in data
    assert "content" in data
    assert "美联储" in data["content"]


@pytest.mark.asyncio
async def test_chat_with_tool_call_mock(client: AsyncClient):
    """Test the agent loop with a tool call followed by a final response."""
    await _seed_news_for_agent()
    token = await register_and_login(client)

    create_resp = await client.post(
        "/api/v1/agent/sessions",
        json={},
        headers=auth_headers(token),
    )
    session_id = create_resp.json()["id"]

    # First LLM call returns a tool call, second returns the final text
    tool_call_response = {
        "choices": [{
            "message": {
                "content": None,
                "role": "assistant",
                "tool_calls": [{
                    "id": "call_1",
                    "type": "function",
                    "function": {
                        "name": "get_latest_news",
                        "arguments": '{"limit": 3}',
                    },
                }],
            }
        }],
        "usage": {"total_tokens": 30},
    }

    final_response = {
        "choices": [{
            "message": {
                "content": "最新新闻包括：Fed Raises Rates [1]",
                "role": "assistant",
            }
        }],
        "usage": {"total_tokens": 60},
    }

    with patch("app.agent.service.AgentService._call_llm", new_callable=AsyncMock) as mock_call:
        mock_call.side_effect = [tool_call_response, final_response]

        resp = await client.post(
            f"/api/v1/agent/sessions/{session_id}/chat",
            json={"message": "有什么最新新闻？"},
            headers=auth_headers(token),
        )

    assert resp.status_code == 200
    data = resp.json()
    assert "Fed Raises Rates" in data["content"]
    assert len(data["tool_calls"]) == 1
    assert data["tool_calls"][0]["name"] == "get_latest_news"


@pytest.mark.asyncio
async def test_get_messages(client: AsyncClient):
    """Test retrieving message history after a chat."""
    await _seed_news_for_agent()
    token = await register_and_login(client)

    create_resp = await client.post(
        "/api/v1/agent/sessions",
        json={},
        headers=auth_headers(token),
    )
    session_id = create_resp.json()["id"]

    mock_llm_response = {
        "choices": [{
            "message": {"content": "你好！", "role": "assistant"}
        }],
        "usage": {"total_tokens": 10},
    }

    with patch("app.agent.service.AgentService._call_llm", new_callable=AsyncMock) as mock_call:
        mock_call.return_value = mock_llm_response

        await client.post(
            f"/api/v1/agent/sessions/{session_id}/chat",
            json={"message": "你好"},
            headers=auth_headers(token),
        )

    resp = await client.get(
        f"/api/v1/agent/sessions/{session_id}/messages",
        headers=auth_headers(token),
    )
    assert resp.status_code == 200
    messages = resp.json()
    assert len(messages) == 2  # user + assistant
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == "你好"
    assert messages[1]["role"] == "assistant"
    assert messages[1]["content"] == "你好！"
