"""Tests for article translation: chunking, JSON parsing, and the API endpoint."""

import asyncio
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient

from app.models.category import Category
from app.models.news import News
from app.models.source import Source
from app.services.translator import (
    _parse_json_object,
    split_html_content,
    translate_article,
)
from tests.conftest import TestSessionLocal, auth_headers, register_and_login


# ── split_html_content ────────────────────────────────────────────────

def test_split_short_content_single_chunk():
    html = "<p>Short paragraph.</p>"
    chunks, fragments = split_html_content(html)
    assert chunks == [html]
    assert fragments == set()


def test_split_long_content_at_block_boundaries():
    paragraph = "<p>" + "word " * 60 + "</p>"
    html = "".join(paragraph for _ in range(6))
    chunks, fragments = split_html_content(html, target_chars=400, hard_cap=800)
    assert len(chunks) > 1
    assert fragments == set()
    # Every chunk must contain only whole blocks (no dangling tags).
    for chunk in chunks:
        assert chunk.count("<p>") == chunk.count("</p>")
        assert chunk.startswith("<p>")
        assert chunk.endswith("</p>")


def test_split_oversized_block_into_fragments():
    long_text = "This is a sentence. " * 300
    html = f"<p>{long_text}</p>"
    chunks, fragments = split_html_content(html, target_chars=400, hard_cap=1000)
    assert len(chunks) > 1
    assert fragments
    assert max(len(chunk) for chunk in chunks) <= 1000


def test_split_preserves_all_content():
    sentences = [f"<p>Sentence number {i} in this paragraph.</p>" for i in range(20)]
    html = "".join(sentences)
    chunks, _ = split_html_content(html, target_chars=200, hard_cap=500)
    assert "".join(chunks).replace(" ", "") == html.replace(" ", "")


# ── _parse_json_object ────────────────────────────────────────────────

def test_parse_plain_json_object():
    assert _parse_json_object('{"title": "你好"}') == {"title": "你好"}


def test_parse_fenced_json_object():
    reply = '```json\n{"content": "<p>译文</p>"}\n```'
    assert _parse_json_object(reply) == {"content": "<p>译文</p>"}


def test_parse_json_with_stray_prose():
    reply = 'Here is the result:\n{"title": "标题"}'
    assert _parse_json_object(reply) == {"title": "标题"}


def test_parse_invalid_reply_raises():
    with pytest.raises(Exception):
        _parse_json_object("no json here at all")


# ── translate_article ─────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_translate_article_merges_chunks_in_order():
    html = "".join(f"<p>{'Paragraph %d content. ' % i * 40}</p>" for i in range(1, 7))

    async def fake_llm_json(client, prompt, max_tokens):
        if '"title"' in prompt:
            return {"title": "翻译后的标题"}
        fragment = prompt.split("[ARTICLE]\n", 1)[1].split("\n[/ARTICLE]", 1)[0]
        return {"content": fragment.replace("Paragraph", "段落").replace("content", "内容")}

    with patch("app.services.translator._llm_json", new=AsyncMock(side_effect=fake_llm_json)):
        result = await translate_article("Original title", html, "Chinese")

    expected = html.replace("Paragraph", "段落").replace("content", "内容")
    assert result["title"] == "翻译后的标题"
    assert result["content"].replace(" ", "") == expected.replace(" ", "")


@pytest.mark.asyncio
async def test_translate_article_respects_concurrency_limit():
    html = "".join(f"<p>{'Paragraph %d content. ' % i * 30}</p>" for i in range(1, 21))
    active = 0
    peak = 0
    lock = asyncio.Lock()

    async def fake_llm_json(client, prompt, max_tokens):
        nonlocal active, peak
        async with lock:
            active += 1
            peak = max(peak, active)
        await asyncio.sleep(0.01)
        async with lock:
            active -= 1
        return {"content": prompt[-20:]}

    with patch("app.services.translator._llm_json", new=AsyncMock(side_effect=fake_llm_json)):
        await translate_article("", html, "Chinese")

    assert peak <= 4  # MAX_CONCURRENT_CHUNKS
    assert peak > 1


# ── API endpoint ──────────────────────────────────────────────────────

async def _seed_one_news() -> int:
    async with TestSessionLocal() as session:
        source = Source(name="TestSource", source_type="rss", base_url="https://example.com", enabled=True)
        session.add(source)
        await session.flush()
        cat = Category(name="Macro", slug="macro", description="Macroeconomics")
        session.add(cat)
        await session.flush()
        news = News(
            source_id=source.id,
            category_id=cat.id,
            title="English title here",
            summary="English summary",
            content="<p>English content paragraph one.</p><p>English content paragraph two.</p>",
            original_url="https://example.com/article",
            published_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
            language="en",
            content_hash="hash-translate",
            status="published",
        )
        session.add(news)
        await session.commit()
        await session.refresh(news)
        return news.id


@pytest.mark.asyncio
async def test_translate_endpoint_success(client: AsyncClient):
    news_id = await _seed_one_news()
    token = await register_and_login(client)

    fake_result = {"title": "中文标题", "content": "<p>中文内容第一段。</p><p>中文内容第二段。</p>"}
    with patch("app.api.v1.news.translate_article", new=AsyncMock(return_value=fake_result)) as mock_translate:
        resp = await client.post(
            f"/api/v1/news/{news_id}/translate",
            json={"target_language": "zh"},
            headers=auth_headers(token),
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["title"] == "中文标题"
    assert "中文内容第一段" in data["content"]
    assert data["target_language"] == "zh"
    mock_translate.assert_awaited_once()

    async with TestSessionLocal() as session:
        news = await session.get(News, news_id)
        assert news.translation_count == 1


@pytest.mark.asyncio
async def test_translate_endpoint_llm_failure_returns_503(client: AsyncClient):
    news_id = await _seed_one_news()
    token = await register_and_login(client)

    with patch("app.api.v1.news.translate_article", new=AsyncMock(side_effect=RuntimeError("boom"))):
        resp = await client.post(
            f"/api/v1/news/{news_id}/translate",
            json={"target_language": "zh"},
            headers=auth_headers(token),
        )

    assert resp.status_code == 503
    assert "翻译服务暂时不可用" in resp.json()["detail"]

    async with TestSessionLocal() as session:
        news = await session.get(News, news_id)
        assert news.translation_count == 0


@pytest.mark.asyncio
async def test_translate_endpoint_rejects_unknown_language(client: AsyncClient):
    news_id = await _seed_one_news()
    token = await register_and_login(client)
    resp = await client.post(
        f"/api/v1/news/{news_id}/translate",
        json={"target_language": "xx"},
        headers=auth_headers(token),
    )
    assert resp.status_code == 400
