"""Tests for agent API endpoints — session CRUD and chat."""

import copy
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.models.category import Category
from app.models.news import News
from app.models.source import Source
from tests.conftest import TestSessionLocal, auth_headers, register_and_login
from tests.test_agent_search import SCREENSHOT_QUESTION, WIRE_HEADLINE
from tests.test_agent_search import news_factory as news_factory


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
            published_at=datetime.now(timezone.utc) - timedelta(days=1),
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
async def test_chat_with_mocked_llm(client: AsyncClient, db_session, news_factory):
    """The screenshot question must search before a no-tool, stale model reply."""
    target = await news_factory(
        id=39, title=WIRE_HEADLINE, original_url=None,
        summary="测试报道提及招股说明书，具体情况待独立核实。",
    )
    await db_session.commit()  # API dependencies use a separate SQLite session.
    token = await register_and_login(client)
    create_resp = await client.post(
        "/api/v1/agent/sessions",
        json={"title": "Screenshot regression"},
        headers=auth_headers(token),
    )
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]
    stale_content = "本地数据库未检索到相关新闻。Anthropic目前尚未上市，估值3500亿美元。"
    snapshots = []

    async def no_tool_reply(messages):
        snapshots.append(copy.deepcopy(messages))
        return {
            "choices": [{"message": {"role": "assistant", "content": stale_content}}],
            "usage": {"total_tokens": 50},
        }

    with patch("app.agent.service.AgentService._call_llm", new_callable=AsyncMock) as mock_call:
        mock_call.side_effect = no_tool_reply
        resp = await client.post(
            f"/api/v1/agent/sessions/{session_id}/chat",
            json={"message": SCREENSHOT_QUESTION},
            headers=auth_headers(token),
        )

    assert resp.status_code == 200
    mock_call.assert_awaited_once()
    # Inspect the first model input: these must be real DB results, not a mocked tool.
    preflight_message = next(message for message in snapshots[0] if message["role"] == "tool")
    preflight_call = next(message for message in snapshots[0] if message.get("tool_calls"))["tool_calls"][0]
    assert preflight_message["tool_call_id"] == preflight_call["id"]
    assert preflight_call["function"]["name"] == "search_local_news"
    assert json.loads(preflight_call["function"]["arguments"]) == {"keyword": WIRE_HEADLINE}
    result = json.loads(preflight_message["content"])
    assert result["status"] == "ok"
    assert result["searched"] is True
    assert result["match_mode"] == "exact_title"
    assert result["scope"]["days"] is None  # A wire dateline is not an explicit date filter.
    assert result["scope"]["date_from"] is None
    assert result["scope"]["date_before"] is None
    assert [item["id"] for item in result["articles"]] == [39]
    assert result["articles"][0]["citation_index"] == 1

    data = resp.json()
    assert data["token_usage"] == 50
    assert len(data["tool_calls"]) == 1  # Mandatory preflight, no model-requested calls.
    assert data["tool_calls"][0]["name"] == "search_local_news"
    assert data["tool_calls"][0]["arguments"] == {"keyword": WIRE_HEADLINE}
    assert data["content"] == stale_content  # non-verification replies are returned as written
    assert data["citations"] == []
    assert "资料摘录" not in data["content"]

    history = await client.get(f"/api/v1/agent/sessions/{session_id}/messages", headers=auth_headers(token))
    assert history.status_code == 200
    messages = history.json()
    assert len(messages) == 2
    assert messages[0]["role"] == "user"
    assert messages[0]["content"] == SCREENSHOT_QUESTION
    saved = messages[1]
    assert saved["role"] == "assistant"
    assert saved["id"] == data["message_id"]
    for field in ("content", "tool_calls", "token_usage"):
        assert saved[field] == data[field]
    assert saved["citations"] in (None, [])  # persisted as null when nothing was cited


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
    assert [call["name"] for call in data["tool_calls"]] == ["search_local_news", "get_latest_news"]
    assert data["tool_calls"][1]["arguments"] == {"limit": 3}
    assert len(data["citations"]) == 1
    assert data["citations"][0]["url"] == "https://example.com/fed-rates"
    assert data["token_usage"] == 90
    assert mock_call.await_count == 2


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

        chat_resp = await client.post(
            f"/api/v1/agent/sessions/{session_id}/chat",
            json={"message": "你好"},
            headers=auth_headers(token),
        )
    assert chat_resp.status_code == 200
    answer = chat_resp.json()
    assert "在本次查询范围未检索到" not in answer["content"]
    assert answer["content"] == "你好！"  # the model's reply is returned as written
    assert answer["citations"] == []
    assert answer["tool_calls"] == []  # greetings never trigger searches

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
    assert messages[1]["id"] == answer["message_id"]
    assert messages[1]["content"] == answer["content"]
    assert messages[1]["tool_calls"] in (None, [])  # persisted as null when no tools ran
    assert messages[1]["citations"] is None
    assert messages[1]["token_usage"] == 10
