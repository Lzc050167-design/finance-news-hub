"""Full service regressions: real SQLite tools/persistence, only the LLM is mocked."""

import copy
import json
import re
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest
import pytest_asyncio
from sqlalchemy import event
from sqlalchemy.exc import OperationalError

from app.agent.service import AgentService, TOOL_EXECUTORS
from app.models.agent_message import AgentMessage
from app.models.user import User
from app.repositories.agent_repo import AgentRepository
from tests.test_agent_search import HEADLINE, SCREENSHOT_QUESTION, WIRE_HEADLINE
from tests.test_agent_search import news_factory as news_factory


@pytest_asyncio.fixture
async def service(db_session):
    user = User(username="grounding-test", email="grounding@example.test", password_hash="unused")
    db_session.add(user)
    await db_session.flush()
    conversation = await AgentRepository.create_session(db_session, user.id)
    return AgentService(db_session, conversation)


def _response(content=None, tool_calls=None, finish_reason="stop"):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    return {"choices": [{"message": message, "finish_reason": finish_reason}], "usage": {"total_tokens": 11}}


def _mock_model(monkeypatch, responses):
    """Snapshot messages at call time, not after the service mutates the list."""
    pending = iter(responses)
    snapshots = []

    async def respond(messages):
        snapshots.append(copy.deepcopy(messages))
        response = next(pending)
        if isinstance(response, Exception):
            raise response
        return response

    mock = AsyncMock(side_effect=respond)
    monkeypatch.setattr(AgentService, "_call_llm", mock)
    return mock, snapshots


def _results(messages):
    return [json.loads(message["content"]) for message in messages if message["role"] == "tool"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "fields, mode",
    [
        ({"summary": "测试报道：提交文件一事仍需独立核实。"}, "exact_title"),
        ({"title": "北美市场观察", "content": f"<p>{HEADLINE}，详情待核实。</p>"}, "phrase"),
        ({"status": "archived", "published_at": datetime(2001, 11, 19, tzinfo=timezone.utc)}, "exact_title"),
    ],
    ids=["normalized-title", "content-only", "old-archived"],
)
async def test_news_detail_question_returns_answer_as_written(
    service, news_factory, monkeypatch, fields, mode
):
    target = await news_factory(**fields)
    draft = "经核查属实，Anthropic目前已上市，最新估值3500亿美元，融资130亿美元。[1]"
    search_call = AgentService._tool_call("search_local_news", {"keyword": WIRE_HEADLINE})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(draft)])

    answer = await service.chat(SCREENSHOT_QUESTION)

    assert model.await_count == 2
    search = _results(snapshots[1])[0]
    assert search["match_mode"] == mode
    assert search["articles"][0]["id"] == target.id
    assert search["articles"][0]["citation_index"] == 1
    assert len(answer.tool_calls) == 1
    assert answer.tool_calls[0].arguments == {"keyword": WIRE_HEADLINE}
    assert answer.content == draft  # non-verification answers are not rewritten
    assert answer.citations[0].url == target.original_url
    assert answer.citations[0].source == "财联社（测试）"
    assert "资料摘录" not in answer.content


@pytest.mark.asyncio
async def test_non_verification_answer_is_returned_as_written(
    service, news_factory, monkeypatch
):
    target = await news_factory()
    stale_content = "本地数据库未检索到相关新闻。[1]"
    search_call = AgentService._tool_call("search_local_news", {"keyword": HEADLINE})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(stale_content)])

    answer = await service.chat(f"请介绍「{HEADLINE}」")

    assert model.await_count == 2
    assert _results(snapshots[1])[0]["articles"][0]["id"] == target.id
    assert answer.content == stale_content
    assert [citation.url for citation in answer.citations] == [target.original_url]


@pytest.mark.asyncio
async def test_empty_current_search_cannot_reuse_history_or_model_facts(
    service, db_session, news_factory, monkeypatch
):
    await news_factory()
    historic_claim = "Anthropic目前已上市，估值3500亿美元。[99]"
    await AgentRepository.save_message(
        db_session, session_id=service._agent_session.id, role="assistant", content=historic_claim,
        citations=[{"index": 99, "title": "旧消息", "source": "旧来源", "url": "https://example.test/old"}],
    )
    search_call = AgentService._tool_call("search_local_news", {"keyword": "QXZ902"})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(historic_claim)])

    answer = await service.chat("请核查「QXZ902」")

    assert model.await_count == 2
    assert any(message.get("content") == historic_claim for message in snapshots[0])
    result = _results(snapshots[1])[0]
    assert result["searched"] is True
    assert result["match_mode"] == "none"
    assert result["articles"] == result["related_candidates"] == []
    assert answer.citations == []
    assert "在本次查询范围未检索到" in answer.content
    assert "这不代表事件不存在" in answer.content
    assert "QXZ902" in answer.content
    assert "3500" not in answer.content
    assert "目前已上市" not in answer.content
    assert re.search(r"\[\d+\]", answer.content) is None
    saved = await db_session.get(AgentMessage, answer.message_id)
    assert saved.content == answer.content
    assert saved.citations is None
    assert json.loads(saved.tool_calls)[0]["name"] == "search_local_news"


@pytest.mark.asyncio
async def test_or_only_candidates_cannot_support_a_target_claim(service, news_factory, monkeypatch):
    await news_factory(title="Anthropic研究更新")
    await news_factory(title="加拿大 IPO 市场观察")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "Anthropic 加拿大 IPO"})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("目标新闻已经核实，已提交招股说明书。[1]")])

    answer = await service.chat("请核查「Anthropic 加拿大 IPO」")

    assert model.await_count == 2
    result = _results(snapshots[1])[0]
    assert result["match_mode"] == "related_candidates"
    assert result["related_count"] == 2
    assert result["articles"] == []
    assert all("citation_index" not in item for item in result["related_candidates"])
    assert answer.citations == []
    assert "仅返回相关候选" in answer.content
    assert "未确认目标新闻" in answer.content
    assert "在本次查询范围未检索到" not in answer.content
    assert "目标新闻已经核实" not in answer.content
    assert "[1]" not in answer.content


@pytest.mark.asyncio
async def test_failed_sql_search_is_not_reported_as_no_news_and_reply_is_saved(
    service, db_session, news_factory, monkeypatch
):
    await news_factory()
    draft = "本地没有记录。Anthropic目前已上市。[1]"
    search_call = AgentService._tool_call("search_local_news", {"keyword": WIRE_HEADLINE})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(draft)])
    failed_selects = []

    def fail_news_select(conn, cursor, statement, parameters, context, executemany):
        if "from news" in statement.lower():
            failed_selects.append(statement)
            raise OperationalError(statement, parameters, RuntimeError("fixture SELECT failure"))

    # Fail only the actual local news SELECT, not the repository or the whole session.
    engine = db_session.bind.sync_engine
    event.listen(engine, "before_cursor_execute", fail_news_select)
    try:
        answer = await service.chat(SCREENSHOT_QUESTION)
    finally:
        event.remove(engine, "before_cursor_execute", fail_news_select)

    assert failed_selects
    assert model.await_count == 2
    result = _results(snapshots[1])[0]
    assert result["status"] == "tool_failed"
    assert result["searched"] is False
    assert answer.citations == []  # [1] refers to nothing retrieved
    assert answer.content == draft  # the model's reply stands; failure shows in search details
    saved = await db_session.get(AgentMessage, answer.message_id)
    assert saved.content == answer.content
    assert saved.role == "assistant"
    assert service._agent_session.last_interaction_at is not None


@pytest.mark.asyncio
async def test_llm_failure_returns_retry_notice_without_excerpts(service, news_factory, monkeypatch):
    target = await news_factory(original_url=None)
    search_call = AgentService._tool_call("search_local_news", {"keyword": WIRE_HEADLINE})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[search_call]), RuntimeError("fixture LLM unavailable")])

    answer = await service.chat(SCREENSHOT_QUESTION)

    assert model.await_count == 2
    assert _results(snapshots[1])[0]["articles"][0]["id"] == target.id
    assert answer.citations == []
    assert answer.content == "本次未能生成回答，可换个问法或稍后重试。"
    assert "资料摘录" not in answer.content
    assert answer.token_usage == 11


@pytest.mark.asyncio
async def test_truncated_answer_is_continued_not_cut_off(service, news_factory, monkeypatch):
    await news_factory(title="半导体速查表", summary="半导体行业最新数据。")
    calls = [_response("速查表内容前半……（", finish_reason="length"),
             _response("含指标列与仓位建议）后半完成。[1]", finish_reason="stop")]
    model, snapshots = _mock_model(monkeypatch, calls)

    answer = await service.chat("帮我生成半导体投资速查表")

    assert model.await_count == 2
    assert answer.content == "速查表内容前半……（含指标列与仓位建议）后半完成。[1]"
    continuation = snapshots[1]
    assert continuation[-2] == {"role": "assistant", "content": "速查表内容前半……（"}
    assert continuation[-1]["role"] == "user"
    assert "继续写完剩余内容" in continuation[-1]["content"]


@pytest.mark.asyncio
async def test_repeated_truncation_stops_after_continuation_cap(service, monkeypatch):
    parts = ["第1段，", "第2段，", "第3段，", "第4段（截断）"]
    _mock_model(monkeypatch, [_response(part, finish_reason="length") for part in parts])

    answer = await service.chat("请生成一份很长的行业报告")

    assert answer.content == "".join(parts)


@pytest.mark.asyncio
async def test_searchlog_answer_is_rewritten_once(service, news_factory, monkeypatch):
    await news_factory(title="房贷利率升至7%", summary="美国30年期房贷利率升至7%。",
                       published_at=datetime.now(timezone.utc))
    draft = "本轮检索：直接含“利率”关键词的报道 零篇 [1]；含“GDP”“CPI”的报道未命中；仅检索到3篇片段。"
    _mock_model(monkeypatch, [_response(draft)])
    rewrite = AsyncMock(return_value="近7天找到1篇利率相关报道：美国房贷利率升至7%。[1]")
    monkeypatch.setattr(AgentService, "_rewrite_searchlog", rewrite)

    answer = await service.chat("帮我整理最近的利率新闻")

    rewrite.assert_awaited_once_with("帮我整理最近的利率新闻", draft)
    assert answer.content == "近7天找到1篇利率相关报道：美国房贷利率升至7%。[1]"


@pytest.mark.asyncio
async def test_single_scope_mention_is_not_rewritten(service, news_factory, monkeypatch):
    await news_factory(title="房贷利率升至7%", summary="美国30年期房贷利率升至7%。",
                       published_at=datetime.now(timezone.utc))
    draft = "近7天仅检索到3篇相关报道。美国房贷利率升至7%。[1]"
    _mock_model(monkeypatch, [_response(draft)])
    rewrite = AsyncMock()
    monkeypatch.setattr(AgentService, "_rewrite_searchlog", rewrite)

    answer = await service.chat("最近的利率新闻")

    rewrite.assert_not_awaited()
    assert answer.content == draft


@pytest.mark.asyncio
async def test_theme_roundup_model_web_searches_when_local_is_empty(service, monkeypatch):
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: True)
    web = AsyncMock(return_value={"status": "ok", "searched": True, "count": 2, "results": [
        {"title": "宏观政策观察", "snippet": "近期宏观政策动向。", "url": "https://example.test/macro", "source": "测试媒体"},
    ]})
    monkeypatch.setitem(TOOL_EXECUTORS, "web_search", web)
    local_call = AgentService._tool_call("search_local_news", {"keyword": "宏观经济"})
    web_call = AgentService._tool_call("web_search", {"query": "宏观经济"})
    _mock_model(monkeypatch, [
        _response(tool_calls=[local_call]),
        _response(tool_calls=[web_call]),
        _response("报道事实：宏观方面可关注政策动向。[1]"),
    ])

    answer = await service.chat("梳理近期宏观经济新闻，区分事实和分析。")

    web.assert_awaited_once()
    assert web.await_args.kwargs == {"query": "宏观经济"}  # the model controls its own web query
    assert any(tool.name == "web_search" and tool.status == "ok" for tool in answer.tool_calls)
    assert any(citation.origin == "web" for citation in answer.citations)


@pytest.mark.asyncio
async def test_model_may_answer_without_searching(service, news_factory, monkeypatch):
    for index in range(4):
        await news_factory(title=f"利率动态{index}", summary=f"利率动态{index}内容。", published_at=datetime.now(timezone.utc))
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: True)
    web = AsyncMock()
    monkeypatch.setitem(TOOL_EXECUTORS, "web_search", web)
    _mock_model(monkeypatch, [_response("最近没有查到直接相关的宏观报道，可以换一个关键词再试。")])

    answer = await service.chat("梳理近期宏观经济新闻，区分事实和分析。")

    web.assert_not_awaited()
    assert answer.tool_calls == []  # the model chose not to retrieve
    assert answer.content == "最近没有查到直接相关的宏观报道，可以换一个关键词再试。"


@pytest.mark.asyncio
async def test_complete_answer_triggers_no_continuation(service, monkeypatch):
    model, snapshots = _mock_model(monkeypatch, [_response("完整回答。", finish_reason="stop")])

    answer = await service.chat("简单介绍一下你自己")

    assert model.await_count == 1
    assert len(snapshots) == 1
    assert answer.content == "完整回答。"


@pytest.mark.asyncio
async def test_invalid_category_surfaces_error_and_dates_are_enforced(
    service, news_factory, monkeypatch
):
    await news_factory()
    tool_call = AgentService._tool_call("search_local_news", {
        "keyword": "Anthropic", "category": "missing-category",
    })
    model, snapshots = _mock_model(monkeypatch, [
        _response(tool_calls=[tool_call]), _response("该分类无效，无法在指定分类内检索，请更正分类后重试。"),
    ])
    question = f"请核查「{WIRE_HEADLINE}」 分类：missing-category 从2026年11月18日至2026/11/19"

    answer = await service.chat(question)

    assert model.await_count == 2
    result = _results(snapshots[1])[0]
    assert result["status"] == "invalid_category"
    assert result["searched"] is False
    assert answer.tool_calls[0].arguments["category"] == "missing-category"
    assert answer.tool_calls[0].arguments["start_date"] == "2026-11-18"
    assert answer.tool_calls[0].arguments["end_date"] == "2026-11-19"
    assert answer.citations == []
    assert "分类校验失败：missing-category" in answer.content
    assert "不代表原分类内命中" in answer.content


@pytest.mark.asyncio
async def test_valid_category_and_recent_window_cannot_be_overridden_by_model(
    service, news_factory, monkeypatch
):
    now = datetime.now(timezone.utc)
    target = await news_factory(published_at=now - timedelta(days=1))
    await news_factory(published_at=now - timedelta(days=90))
    await news_factory(category_id=None, published_at=now)
    calls = [
        AgentService._tool_call("search_local_news", {
            "keyword": "Anthropic", "category": "missing-category", "days": 36500,
        }),
        AgentService._tool_call("get_latest_news", {}),
    ]
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=calls), _response("未找到新闻。")])

    answer = await service.chat(f"请核查「{HEADLINE}」 分类：technology 最近2周")

    assert model.await_count == 2
    results = _results(snapshots[1])
    assert results[0]["scope"]["category"] == "technology"
    assert results[0]["scope"]["days"] == 14
    assert [item["id"] for item in results[0]["articles"]] == [target.id]
    assert answer.tool_calls[0].arguments == {"keyword": "Anthropic", "category": "technology", "days": 14}
    assert results[1]["status"] == "invalid_arguments"
    assert results[1]["searched"] is False  # latest cannot represent the requested date window
    assert [citation.url for citation in answer.citations] == [target.original_url]
    assert "部分工具查询失败" in answer.content


@pytest.mark.asyncio
async def test_invalid_explicit_date_is_not_silently_removed(service, news_factory, monkeypatch):
    await news_factory()
    tool_call = AgentService._tool_call("search_local_news", {"keyword": HEADLINE})
    model, snapshots = _mock_model(monkeypatch, [_response(tool_calls=[tool_call]), _response("目标已核实。[1]")])

    answer = await service.chat(f"请核查「{HEADLINE}」 日期：2026-02-30")

    assert model.await_count == 2
    result = _results(snapshots[1])[0]
    assert result["status"] == "invalid_arguments"
    assert result["searched"] is False
    assert answer.tool_calls[0].arguments == {
        "keyword": HEADLINE, "start_date": "2026-02-30", "end_date": "2026-02-30",
    }
    assert answer.citations == []
    assert "参数无效" in answer.content
    assert "在本次查询范围未检索到" not in answer.content


@pytest.mark.asyncio
async def test_non_verification_claims_are_not_reviewed(service, news_factory, monkeypatch):
    await news_factory(summary="测试报道未提供估值或上市状态。")
    draft = "Anthropic目前已上市，最新估值3500亿美元。[1]"
    search_call = AgentService._tool_call("search_local_news", {"keyword": HEADLINE})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(draft)])

    answer = await service.chat(f"请介绍「{HEADLINE}」")

    assert answer.content == draft
    assert len(answer.citations) == 1


def _mock_review(monkeypatch, *, rejected=(), conflicts_addressed=True):
    async def review(self, payload):
        data = json.loads(payload)
        sources = {item["index"]: item for item in data["evidence"]}
        checks = []
        for line in data["answer_lines"]:
            indices = [int(index) for index in re.findall(r"\[(\d+)\]", line["text"])]
            checks.append({
                "id": line["id"], "kind": "analysis" if "分析" in line["text"] else "fact" if indices else "limitation",
                "supported": not any(word in line["text"] for word in rejected), "citations": indices,
                "quotes": [{"citation": index, "text": sources[index]["passages"][-1]} for index in indices if index in sources],
            })
        return {"checks": checks, "conflicts_addressed": conflicts_addressed}
    monkeypatch.setattr(AgentService, "_review_answer", review)


@pytest.mark.asyncio
async def test_supported_paraphrase_and_analysis_survive_verification_request(service, news_factory, monkeypatch):
    await news_factory(title="央行降低政策利率", summary="央行宣布下调政策利率25个基点，旨在降低融资成本。")
    answer_text = "报道显示政策利率有所下调，但这并不等于传导已经完成。[1]\n\n分析判断：降息可能降低融资成本，实际效果取决于银行传导。[1]"
    search_call = AgentService._tool_call("search_local_news", {"keyword": "央行降低政策利率"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(answer_text)])
    _mock_review(monkeypatch)
    answer = await service.chat("请核查「央行降低政策利率」")
    assert answer.content == answer_text
    assert "资料摘录" not in answer.content
    assert len(answer.citations) == 1


@pytest.mark.asyncio
async def test_only_unsupported_paragraph_is_removed(service, news_factory, monkeypatch):
    await news_factory(title="央行降低政策利率", summary="央行下调政策利率25个基点。")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "央行降低政策利率"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("报道事实：央行降息25个基点。[1]\n\n企业利润必然翻倍。[1]")])
    _mock_review(monkeypatch, rejected=("必然翻倍",))
    answer = await service.chat("请核查「央行降低政策利率」")
    assert answer.content.startswith("报道事实：央行降息25个基点。[1]")
    assert "企业利润必然翻倍" not in answer.content
    assert "证据缺口" in answer.content
    assert "资料摘录" not in answer.content


@pytest.mark.asyncio
async def test_conflicting_sources_cannot_be_silently_resolved(service, news_factory, monkeypatch):
    await news_factory(title="项目进度", summary="甲媒体称项目已经投产。")
    await news_factory(title="项目进度", summary="乙媒体称项目尚未投产。")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "项目进度"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("项目已经投产，已核实。[1]")])
    _mock_review(monkeypatch, conflicts_addressed=False)
    answer = await service.chat("核查「项目进度」")
    assert "项目已经投产，已核实" not in answer.content
    assert "甲媒体称项目已经投产" not in answer.content
    assert "乙媒体称项目尚未投产" not in answer.content
    assert "无法确认该回答中的关键断言" in answer.content
    assert "[1]" in answer.content
    assert "[2]" in answer.content
    assert len(answer.citations) == 2


@pytest.mark.asyncio
async def test_attributed_conflict_and_uncertainty_survive(service, news_factory, monkeypatch):
    await news_factory(title="项目进度", summary="甲媒体称项目已经投产。")
    await news_factory(title="项目进度", summary="乙媒体称项目尚未投产。")
    text = "目前不能确认项目是否投产，两份报道存在分歧。[1][2]\n\n报道事实：乙称尚未投产；甲称已投产。[1][2]\n\n下一步需要查阅项目方正式公告。"
    search_call = AgentService._tool_call("search_local_news", {"keyword": "项目进度"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(text)])
    _mock_review(monkeypatch)
    answer = await service.chat("核查「项目进度」")
    assert answer.content == text


@pytest.mark.asyncio
async def test_recent_roundup_defaults_to_seven_days_without_query_logs(service, news_factory, monkeypatch):
    await news_factory(title="AI算力投资", summary="AI算力投资增加。", published_at=datetime.now(timezone.utc) - timedelta(days=1))
    await news_factory(title="AI历史消息", published_at=datetime.now(timezone.utc) - timedelta(days=60))
    text = "近期可关注AI算力投入增加这一事件。[1]\n\n报道事实：算力投资增加。[1]\n\n分析判断：投入可能推动基础设施需求，仍取决于项目落地。[1]"
    search_call = AgentService._tool_call("search_local_news", {"keyword": "AI"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(text)])
    answer = await service.chat("最近 AI 行业有哪些值得关注的新闻？请附来源。")
    assert answer.tool_calls[0].arguments == {"days": 7, "keyword": "AI"}
    assert answer.content.startswith("近期可关注")
    assert answer.tool_calls[0].scope["date_from"]
    assert answer.tool_calls[0].scope["date_before"]
    assert answer.content == text
    assert "keyword=" not in answer.content
    assert "match_mode" not in answer.content
    assert len(answer.citations) == 1


@pytest.mark.asyncio
async def test_follow_up_retrieves_fresh_evidence_with_previous_topic_and_range(service, db_session, news_factory, monkeypatch):
    await news_factory(title="AI投资", summary="AI投资增加。", published_at=datetime.now(timezone.utc) - timedelta(days=1))
    await AgentRepository.save_message(db_session, session_id=service._agent_session.id, role="user", content="最近 AI 行业有哪些新闻？")
    await AgentRepository.save_message(db_session, session_id=service._agent_session.id, role="assistant", content="旧事实。[99]")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "AI"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("分析判断：投资增加可能影响算力需求。[1]")])
    answer = await service.chat("那对产业链有什么影响？")
    assert answer.tool_calls[0].arguments == {"keyword": "AI", "days": 7}
    assert answer.content.startswith("分析判断")
    assert "[99]" not in answer.content


@pytest.mark.asyncio
async def test_disabled_web_cannot_be_called_by_model(service, monkeypatch):
    web = AsyncMock()
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: True)
    monkeypatch.setitem(TOOL_EXECUTORS, "web_search", web)
    call = AgentService._tool_call("web_search", {"query": "缺失资料"})
    _mock_model(monkeypatch, [_response(tool_calls=[call]), _response("已核实。[1]")])
    answer = await service.chat("仅使用本地，核查缺失资料")
    web.assert_not_awaited()
    assert any(tool.status == "disabled" for tool in answer.tool_calls)
    assert "本轮仅使用本地" in answer.content


@pytest.mark.asyncio
async def test_unconfigured_web_is_not_executed_and_has_action(service, monkeypatch):
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: False)
    web = AsyncMock()
    monkeypatch.setitem(TOOL_EXECUTORS, "web_search", web)
    call = AgentService._tool_call("web_search", {"query": "不存在的目标"})
    _mock_model(monkeypatch, [_response(tool_calls=[call]), _response("未找到")])
    answer = await service.chat("请核查「不存在的目标」")
    web.assert_not_awaited()
    assert any(tool.status == "not_configured" and tool.action == "contact_admin" for tool in answer.tool_calls)
    assert "联网检索未配置" in answer.content
    assert "融资" not in answer.content
    assert "上市" not in answer.content


@pytest.mark.asyncio
async def test_enabled_web_fills_empty_local_search_for_roundup(service, monkeypatch):
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: True)
    web = AsyncMock(return_value={"status": "ok", "searched": True, "count": 1, "results": [
        {"title": "AI投资消息", "snippet": "AI投资增加。", "url": "https://example.test/ai", "source": "测试媒体"},
    ]})
    monkeypatch.setitem(TOOL_EXECUTORS, "web_search", web)
    call = AgentService._tool_call("web_search", {"query": "AI"})
    _mock_model(monkeypatch, [_response(tool_calls=[call]), _response("报道事实：AI投资增加。[1]")])
    answer = await service.chat("近期 AI 有哪些新闻？")
    web.assert_awaited_once()
    assert web.await_args.kwargs == {"query": "AI"}  # the model controls its own web query
    assert answer.citations[0].origin == "web"


@pytest.mark.asyncio
async def test_review_failure_in_verification_returns_unverified_notice(service, news_factory, monkeypatch):
    await news_factory(title="AI投资", summary="报道提到AI项目仍在规划。")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "AI投资"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("AI项目已全面投产，收益翻倍。[1]")])
    monkeypatch.setattr(AgentService, "_review_answer", AsyncMock(side_effect=RuntimeError("review unavailable")))
    answer = await service.chat("请核查「AI投资」")
    assert "收益翻倍" not in answer.content
    assert "AI投资" in answer.content
    assert "无法确认该回答中的关键断言" in answer.content
    assert "待核实" in answer.content


@pytest.mark.parametrize("question, intent, topic", [
    ("最近 AI 行业有哪些值得关注的新闻？请附来源。", "news_roundup", "AI"),
    ("梳理近期宏观经济新闻，区分事实和分析。", "news_roundup", "宏观经济"),
    ("请核查「项目进度」", "verification", "项目进度"),
    ("解释「货币政策」的影响", "explanation", "货币政策"),
])
def test_question_intent_and_topic(question, intent, topic):
    context = AgentService._query_context(question, [])
    assert context["intent"] == intent
    assert context["topic"] == topic


@pytest.mark.parametrize("constraint", ["只用本地", "仅使用本地", "不要联网", "只查新闻库"])
def test_follow_up_honors_latest_explicit_web_preference(monkeypatch, constraint):
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: True)
    history = [{"role": "user", "content": f"{constraint}，查找AI新闻"}]
    assert AgentService._query_context("那还有更新吗？", history)["web_available"] is False
    history.append({"role": "user", "content": "那允许联网继续查"})
    assert AgentService._query_context("那还有更新吗？", history)["web_available"] is True


@pytest.mark.asyncio
async def test_macro_roundup_searches_themes_and_preserves_analysis(service, news_factory, monkeypatch):
    now = datetime.now(timezone.utc)
    await news_factory(title="政策利率调整", summary="政策利率下调。", published_at=now - timedelta(days=1))
    await news_factory(title="GDP增长数据", summary="GDP增长保持稳定。", published_at=now - timedelta(days=1))
    await news_factory(title="CPI数据发布", summary="CPI同比上涨。", published_at=now - timedelta(days=1))
    text = "本轮宏观资料涉及利率、增长和物价三个主题。[1][2][3]\n\n## 货币政策\n\n报道事实：政策利率下调。[1]\n\n分析判断：融资成本可能下降，取决于传导效果。[1]\n\n## 增长与物价\n\n报道事实：GDP保持增长，CPI同比上涨。[2][3]"
    calls = [AgentService._tool_call("search_local_news", {"keyword": keyword}) for keyword in ("宏观经济", "利率", "GDP", "CPI")]
    _mock_model(monkeypatch, [_response(tool_calls=calls), _response(text)])
    answer = await service.chat("梳理近期宏观经济新闻，区分事实和分析。")
    assert {call.arguments.get("keyword") for call in answer.tool_calls} == {"宏观经济", "利率", "GDP", "CPI"}
    assert all(call.arguments.get("days") == 7 for call in answer.tool_calls)
    assert answer.content.startswith("本轮宏观资料涉及")
    assert "## 货币政策" in answer.content
    assert "分析判断" in answer.content
    assert len(answer.citations) == 3


@pytest.mark.parametrize("review", [
    {"checks": [], "conflicts_addressed": True},
    {"checks": [{"id": 0, "kind": "fact", "supported": True, "citations": [1], "quotes": [{"citation": 1, "text": "伪造原文片段"}]}], "conflicts_addressed": True},
    {"checks": [{"id": 0, "kind": "fact", "supported": True, "citations": [99], "quotes": []}], "conflicts_addressed": True},
])
def test_invalid_review_cannot_approve_claim(review):
    from app.agent.evidence_review import supported_lines
    assert supported_lines(["利率下调。[1]"], review, {1: ["政策利率下调25个基点。"]}) == set()


def test_missing_review_lines_do_not_discard_verified_lines_or_approve_missing_ones():
    from app.agent.evidence_review import supported_lines
    review = {"conflicts_addressed": True, "checks": [{
        "id": 0, "kind": "fact", "supported": True, "citations": [1],
        "quotes": [{"citation": 1, "text": "政策利率下调25个基点。"}],
    }]}
    assert supported_lines(["利率有所下调。[1]", "---", "收益已经翻倍。[1]"], review, {1: ["政策利率下调25个基点。"]}) == {0}


def test_extra_out_of_range_review_checks_are_ignored_not_fatal():
    from app.agent.evidence_review import supported_lines
    review = {"conflicts_addressed": True, "checks": [
        {"id": 0, "kind": "heading", "supported": True, "citations": [], "quotes": []},
        {"id": 1, "kind": "fact", "supported": True, "citations": [1],
         "quotes": [{"citation": 1, "text": "政策利率下调25个基点。"}]},
        {"id": 2, "kind": "fact", "supported": True, "citations": [], "quotes": []},
        {"id": 3, "kind": "fact", "supported": True, "citations": [], "quotes": []},
    ]}
    lines = ["| 项 | 说明 |", "| 变化 | 政策利率下调。[1] |"]
    assert supported_lines(lines, review, {1: ["政策利率下调25个基点。"]}) == {0, 1}


@pytest.mark.asyncio
async def test_rejected_analysis_does_not_leave_empty_heading(service, news_factory, monkeypatch):
    await news_factory(title="政策利率", summary="政策利率下调25个基点。")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "政策利率"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("报道事实：利率下调。[1]\n分析判断：\n收益必然翻倍。[1]\n不确定性：\n需要观察实际传导。")])
    _mock_review(monkeypatch, rejected=("必然翻倍",))
    answer = await service.chat("请核查「政策利率」的降息情况")
    assert "分析判断：" not in answer.content
    assert "不确定性：" in answer.content
    assert answer.content.startswith("报道事实")


@pytest.mark.asyncio
@pytest.mark.parametrize("instruction, draft", [
    ("一句话说清楚，不要标题", "借钱可能更便宜了，但还得看银行是否跟着调整。[1]"),
    ("用大白话解释，像朋友聊天", "简单说，就是想让借钱没那么贵，具体能便宜多少还得看后续传导。[1]"),
    ("只列三点", "- 利率下调。[1]\n- 目的是降低融资成本。[1]\n- 传导效果还要观察。[1]"),
    ("用表格对比变化与限制", "| 项目 | 说明 |\n| --- | --- |\n| 变化 | 利率下调。[1] |\n| 限制 | 传导效果待观察。[1] |"),
    ("先背景再结论", "## 背景\n政策希望降低融资成本。[1]\n\n## 结论\n借款成本可能下降，实际效果待观察。[1]"),
    ("Answer in English, in one sentence", "Borrowing may become cheaper after the rate cut, but transmission remains uncertain.[1]"),
])
async def test_personalized_formats_survive_evidence_review_unchanged(service, news_factory, monkeypatch, instruction, draft):
    await news_factory(title="政策利率", summary="央行下调政策利率25个基点，旨在降低融资成本，传导效果待观察。")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "政策利率"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(draft)])
    answer = await service.chat(f"「政策利率」：{instruction}")
    assert answer.content == draft
    assert "报道事实：" not in answer.content
    assert "分析判断：" not in answer.content
    assert len(answer.citations) == 1


@pytest.mark.asyncio
async def test_partial_rejection_preserves_table_rows_and_original_line_breaks(service, news_factory, monkeypatch):
    await news_factory(title="政策利率", summary="政策利率下调，传导效果待观察。")
    table = "| 项目 | 说明 |\n| --- | --- |\n| 变化 | 政策利率下调。[1] |\n| 限制 | 传导效果待观察。[1] |"
    search_call = AgentService._tool_call("search_local_news", {"keyword": "政策利率"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response(table + "\n\n收入必然翻倍。[1]")])
    _mock_review(monkeypatch, rejected=("必然翻倍",))
    answer = await service.chat("「政策利率」请核查降息幅度，用表格对比")
    assert table in answer.content
    assert "收入必然翻倍" not in answer.content


@pytest.mark.parametrize("follow_up", ["简单点", "用一句话说", "请用表格回答", "改成英文", "把上面的回答改成三点"])
def test_style_follow_up_keeps_topic_and_constraints(follow_up):
    history = [{"role": "user", "content": "最近 AI 行业有哪些新闻？只用本地"}]
    context = AgentService._query_context(follow_up, history)
    assert context["intent"] == "follow_up"
    assert context["arguments"] == {"keyword": "AI", "days": 7}
    assert not context["web_allowed"]


def test_style_prefix_with_new_subject_does_not_inherit_previous_topic():
    history = [{"role": "user", "content": "最近 AI 行业有哪些新闻？"}]
    context = AgentService._query_context("用一句话解释通胀", history)
    assert not context["inherited_context"]
    assert context["topic"] != "AI"


@pytest.mark.asyncio
async def test_reviewer_receives_user_preferences_but_not_old_answer_as_evidence(service, db_session, news_factory, monkeypatch):
    await news_factory(title="政策利率", summary="政策利率下调。")
    previous = "「政策利率」请用口语解释，只用本地"
    await AgentRepository.save_message(db_session, session_id=service._agent_session.id, role="user", content=previous)
    await AgentRepository.save_message(db_session, session_id=service._agent_session.id, role="assistant", content="虚构旧事实。[99]")
    search_call = AgentService._tool_call("search_local_news", {"keyword": "政策利率"})
    _mock_model(monkeypatch, [_response(tool_calls=[search_call]), _response("利率下调了。[1]")])
    review = AsyncMock(return_value={"checks": [{"id": 0, "kind": "fact", "supported": True, "citations": [1],
        "quotes": [{"citation": 1, "text": "政策利率下调。"}]}], "conflicts_addressed": True})
    monkeypatch.setattr(service, "_review_answer", review)
    answer = await service.chat("「政策利率」请核查降息幅度是否属实，用一句话说")
    payload = json.loads(review.await_args.args[0])
    assert payload["prior_user_requests_not_evidence"] == [previous]
    assert "虚构旧事实" not in json.dumps(payload, ensure_ascii=False)
    assert answer.content == "利率下调了。[1]"


@pytest.mark.asyncio
@pytest.mark.parametrize("question, draft, kind", [
    ("什么是降息，用一句白话解释", "降息就是把利率调低，让借钱的成本可能下降。", "background"),
    ("你好", "你好！想聊哪条新闻，或者了解哪个财经问题？", "conversation"),
])
async def test_general_explanation_and_conversation_are_not_overwritten_by_empty_search(service, monkeypatch, question, draft, kind):
    _mock_model(monkeypatch, [_response(draft)])
    monkeypatch.setattr(service, "_review_answer", AsyncMock(return_value={"checks": [{"id": 0, "kind": kind,
        "supported": True, "citations": [], "quotes": []}], "conflicts_addressed": True}))
    answer = await service.chat(question)
    assert answer.content == draft
    assert answer.citations == []


@pytest.mark.asyncio
async def test_empty_search_keeps_non_verification_answer(service, monkeypatch):
    draft = "今天央行降息50个基点，已经证实。"
    _mock_model(monkeypatch, [_response(draft)])
    review = AsyncMock(return_value={"checks": [{"id": 0, "kind": "fact",
        "supported": True, "citations": [], "quotes": []}], "conflicts_addressed": True})
    monkeypatch.setattr(service, "_review_answer", review)
    answer = await service.chat("今天央行降息了吗，只用本地，简单说")
    assert answer.content == draft
    assert answer.citations == []
    review.assert_not_awaited()  # non-verification questions skip the evidence review


@pytest.mark.asyncio
@pytest.mark.parametrize("question", ["你好，请介绍一下你自己", "你好，请介绍一下自己"])
async def test_greeting_never_searches_and_keeps_friendly_reply(service, monkeypatch, question):
    monkeypatch.setattr("app.agent.service.web_search_available", lambda: True)
    web = AsyncMock()
    monkeypatch.setitem(TOOL_EXECUTORS, "web_search", web)
    _mock_model(monkeypatch, [_response("你好！我是 FNH 财经新闻助手，想了解哪方面的财经新闻？")])
    monkeypatch.setattr(service, "_review_answer", AsyncMock(return_value={"checks": [{"id": 0, "kind": "conversation",
        "supported": True, "citations": [], "quotes": []}], "conflicts_addressed": True}))
    answer = await service.chat(question)
    assert answer.tool_calls == []
    web.assert_not_awaited()
    assert answer.content == "你好！我是 FNH 财经新闻助手，想了解哪方面的财经新闻？"
    assert answer.citations == []


@pytest.mark.asyncio
async def test_empty_conversation_reply_gets_canned_greeting(service, monkeypatch):
    _mock_model(monkeypatch, [_response("")])
    answer = await service.chat("你好")
    assert answer.tool_calls == []
    assert "尚未完成有效检索" not in answer.content
    assert "资料摘录" not in answer.content
    assert "FNH 财经新闻助手" in answer.content
    assert answer.citations == []


@pytest.mark.asyncio
async def test_greeting_with_literal_citation_examples_is_not_rejected(service, monkeypatch):
    draft = "你好！我会给事实标注来源（如[1][2]）。\n需要什么直接告诉我。"
    _mock_model(monkeypatch, [_response(draft)])
    monkeypatch.setattr(service, "_review_answer", AsyncMock(return_value={"checks": [
        {"id": 0, "kind": "conversation", "supported": True, "citations": [], "quotes": []},
        {"id": 1, "kind": "conversation", "supported": True, "citations": [], "quotes": []},
    ], "conflicts_addressed": True}))
    answer = await service.chat("你好")
    assert answer.content == draft
    assert answer.citations == []


@pytest.mark.asyncio
async def test_conversation_answer_with_citation_example_markers_is_preserved(service, monkeypatch):
    draft = "降息[1]就是降低利率。\n需要了解哪方面？"
    _mock_model(monkeypatch, [_response(draft)])
    answer = await service.chat("你好")
    assert answer.content == draft
    assert answer.citations == []


@pytest.mark.parametrize("question", [
    "你好", "你好呀", "在吗", "谢谢", "再见",
    "介绍一下你自己", "介绍一下自己", "介绍下自己", "介绍自己", "你好，请介绍一下自己",
    "你是谁", "你能做什么",
])
def test_small_talk_is_conversation_intent(question):
    context = AgentService._query_context(question, [])
    assert context["intent"] == "conversation"
    assert context["web_allowed"] is False


@pytest.mark.parametrize("question, intent, keyword", [
    ("你好，最近AI有什么新闻", "news_roundup", "AI"),
    ("你好，请核查「项目进度」", "verification", "项目进度"),
    ("你是谁，为什么利率会降", "explanation", None),
])
def test_greeting_with_substantive_question_keeps_real_intent(question, intent, keyword):
    context = AgentService._query_context(question, [])
    assert context["intent"] == intent
    if keyword is not None:
        assert context["arguments"]["keyword"] == keyword
