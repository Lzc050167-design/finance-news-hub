"""Mock-only provider contracts; no external HTTP requests or live credentials."""

import json
import re
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.agent.tools import executors
from app.agent.tools.definitions import TOOL_DEFINITIONS


NOW = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)
FAKE_KEY = "mock-secret-never-expose"


@pytest.fixture(autouse=True)
def mock_provider(monkeypatch):
    """Intercept every search client, including tests expecting no request at all."""
    original_client = httpx.AsyncClient
    state = {"requests": [], "clients": 0, "payload": {}, "status": 200}

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    def respond(request):
        state["requests"].append(request)
        if "exception" in state:
            raise state["exception"]
        if "body" in state:
            return httpx.Response(state["status"], text=state["body"])
        return httpx.Response(state["status"], json=state["payload"])

    def client(**kwargs):
        state["clients"] += 1
        return original_client(transport=httpx.MockTransport(respond), **kwargs)

    monkeypatch.setattr(executors, "datetime", Clock)
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_API_KEY", FAKE_KEY)
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", "serpapi")
    monkeypatch.setattr(executors.httpx, "AsyncClient", client)
    return state


def assert_actionable_error(result, status):
    assert result["status"] == status
    assert result["searched"] is False
    assert result["results"] == []
    assert result["count"] == 0
    assert result["error"]
    assert re.search(r"[\u4e00-\u9fff]", result["message"])
    assert re.search(r"[\u4e00-\u9fff]", result["action"])
    assert FAKE_KEY not in json.dumps(result, ensure_ascii=False)


@pytest.mark.parametrize("provider,key,available", [
    ("serpapi", FAKE_KEY, True), ("BING", FAKE_KEY, True), ("", FAKE_KEY, True),
    ("  serpapi  ", FAKE_KEY, True), ("unknown", FAKE_KEY, False),
    ("bing", "", False), ("serpapi", "  ", False),
])
def test_availability_is_supported_configuration_only(monkeypatch, mock_provider, provider, key, available):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", provider)
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_API_KEY", key)
    assert executors.web_search_available() is available
    assert mock_provider["clients"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("provider,key", [("bing", ""), ("unknown", FAKE_KEY), ("serpapi", " ")])
async def test_unconfigured_is_not_a_search(monkeypatch, mock_provider, provider, key):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", provider)
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_API_KEY", key)
    result = await executors.web_search(None, query="IPO", days=7)
    assert_actionable_error(result, "not_configured")
    assert result["scope"]["days"] == 7
    assert mock_provider["clients"] == 0
    assert mock_provider["requests"] == []


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["serpapi", "bing", ""])
async def test_successful_empty_search_is_distinct_from_failure(monkeypatch, mock_provider, provider):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", provider)
    mock_provider["payload"] = {"webPages": {"value": []}} if provider == "bing" else {"organic_results": []}
    result = await executors.web_search(None, query="IPO")
    assert result["status"] == "ok"
    assert result["searched"] is True
    assert result["count"] == 0
    assert result["results"] == []
    assert "error" not in result
    assert result["scope"]["provider"] == (provider or "serpapi")
    assert result["scope"]["date_from"] is result["scope"]["date_before"] is None
    assert result["scope"]["provider_time_filter"] == {}
    assert len(mock_provider["requests"]) == 1


@pytest.mark.asyncio
async def test_serpapi_known_zero_hit_message_is_not_provider_failure(mock_provider):
    mock_provider["payload"] = {
        "search_metadata": {"status": "Success"},
        "error": "Google hasn't returned any results for this query.",
    }
    result = await executors.web_search(None, query="release", days=7)
    assert result["status"] == "ok"
    assert result["searched"] is True
    assert result["count"] == 0
    assert "error" not in result


@pytest.mark.asyncio
async def test_serpapi_publication_dates_sources_and_calendar_filter(mock_provider):
    mock_provider["payload"] = {"organic_results": [
        {"title": "Official release", "link": "https://agency.gov.cn/release", "snippet": "Report",
         "source": {"name": "官方发布", "icon": "unused"}, "published_at": "2026-11-19T10:00:00Z",
         "date": "Nov 1, 2026"},
        {"title": "Coverage", "link": "https://media.test/story", "source": "测试媒体", "date": "Nov 18, 2026"},
        {"title": "Old", "link": "https://media.test/old", "date": "2026-11-17"},
        {"title": "Later", "link": "https://media.test/later", "date": "2026-11-20"},
        {"title": "Undated", "link": "https://media.test/unknown"},
        {"title": "Ambiguous", "link": "https://media.test/ambiguous", "date": "Nov 19"},
    ]}
    result = await executors.web_search(None, query="release", start_date="2026-11-18", end_date="2026-11-19")
    assert result["status"] == "ok"
    assert result["searched"] is True
    assert result["count"] == 2
    first, second = result["results"]
    assert first["source"] == "官方发布"
    assert first["source_domain"] == "agency.gov.cn"
    assert first["source_quality"] == "official_domain"
    assert "not independent verification" in first["quality_basis"]
    assert first["date_source"] == "published_at"
    assert first["published_at"] == "2026-11-19T10:00:00+00:00"
    assert first["date_raw"] == "2026-11-19T10:00:00Z"
    assert first["eligible_for_time_scope"] is True
    assert second["source"] == "测试媒体"
    assert second["source_quality"] == "unassessed"
    assert second["date_source"] == "date"
    assert second["date_precision"] == "day"
    assert result["scope"]["excluded_undated_count"] == 2
    assert result["scope"]["excluded_out_of_range_count"] == 2
    request = mock_provider["requests"][0]
    assert request.url.host == "serpapi.com"
    assert request.url.params["tbs"] == "cdr:1,cd_min:11/18/2026,cd_max:11/19/2026"
    assert int(request.url.params["num"]) > result["scope"]["limit"]


@pytest.mark.asyncio
async def test_bing_never_uses_crawl_date_as_publication_date(monkeypatch, mock_provider):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", "bing")
    mock_provider["payload"] = {"webPages": {"value": [
        {"name": "Published", "url": "https://media.test/current", "publisher": [{"name": "测试媒体"}],
         "datePublished": "2026-11-19T23:30:00-05:00", "dateLastCrawled": "2020-01-01T00:00:00Z"},
        {"name": "Old", "url": "https://media.test/old", "datePublished": "2020-01-01",
         "dateLastCrawled": "2026-11-20T10:00:00Z"},
        {"name": "Crawled only", "url": "https://media.test/crawled", "dateLastCrawled": "2026-11-20T10:00:00Z"},
    ]}}
    result = await executors.web_search(None, query="release", days=7)
    assert result["count"] == 1
    article = result["results"][0]
    assert article["source"] == "测试媒体"
    assert article["date_source"] == "datePublished"
    assert article["published_at"] == "2026-11-20T04:30:00+00:00"
    assert result["scope"]["excluded_undated_count"] == 1
    assert result["scope"]["excluded_out_of_range_count"] == 1
    request = mock_provider["requests"][0]
    assert request.url.host == "api.bing.microsoft.com"
    assert request.headers["Ocp-Apim-Subscription-Key"] == FAKE_KEY
    assert request.url.params["freshness"] == "2026-11-13..2026-11-20"
    assert "api_key" not in request.url.params


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["serpapi", "bing"])
async def test_days_enforce_exact_lower_and_current_upper_bound(monkeypatch, mock_provider, provider):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", provider)
    times = [NOW - timedelta(days=7), NOW - timedelta(days=7, seconds=1), NOW + timedelta(seconds=1)]
    date_field = "published_at" if provider == "serpapi" else "datePublished"
    items = [{"title": str(i), "name": str(i), "link": f"https://test.test/{i}",
              "url": f"https://test.test/{i}", date_field: value.isoformat()} for i, value in enumerate(times)]
    mock_provider["payload"] = {"organic_results": items} if provider == "serpapi" else {"webPages": {"value": items}}
    result = await executors.web_search(None, query="release", days=7)
    assert result["count"] == 1
    assert result["results"][0]["title"] == "0"
    assert result["scope"]["date_from"] == times[0].isoformat()
    assert result["scope"]["date_before"] == NOW.isoformat()
    assert result["scope"]["excluded_out_of_range_count"] == 2


@pytest.mark.asyncio
async def test_days_and_explicit_dates_intersect_without_broadening(mock_provider):
    mock_provider["payload"] = {"organic_results": [
        {"title": "Within", "link": "https://media.test/1", "date": "2026-11-19"},
        {"title": "Before", "link": "https://media.test/2", "date": "2026-11-18"},
        {"title": "After", "link": "https://media.test/3", "date": "2026-11-20"},
    ]}
    result = await executors.web_search(None, query="release", days=7, start_date="2026-11-19", end_date="2026-11-19")
    assert result["count"] == 1
    assert result["scope"]["date_from"] == "2026-11-19T00:00:00+00:00"
    assert result["scope"]["date_before"] == "2026-11-20T00:00:00+00:00"
    assert mock_provider["requests"][0].url.params["tbs"] == "cdr:1,cd_min:11/19/2026,cd_max:11/19/2026"


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["serpapi", "bing"])
@pytest.mark.parametrize("bounds", [{"start_date": "2026-11-19"}, {"end_date": "2026-11-19"}])
async def test_open_date_ranges_are_forwarded_and_preserved(monkeypatch, mock_provider, provider, bounds):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", provider)
    result = await executors.web_search(None, query="release", **bounds)
    scope = result["scope"]
    assert scope["start_date"] == bounds.get("start_date")
    assert scope["end_date"] == bounds.get("end_date")
    assert (scope["date_from"] is None) == ("start_date" not in bounds)
    assert (scope["date_before"] is None) == ("end_date" not in bounds)
    assert scope["provider_time_filter"]
    assert all(mock_provider["requests"][0].url.params[key] == value for key, value in scope["provider_time_filter"].items())


@pytest.mark.asyncio
async def test_all_undated_results_are_not_time_scoped_evidence(mock_provider):
    mock_provider["payload"] = {"organic_results": [
        {"title": "Undated", "link": "https://media.test/1"},
        {"title": "Invalid date", "link": "https://media.test/2", "date": "2026-02-30"},
    ]}
    result = await executors.web_search(None, query="release", days=7)
    assert result["status"] == "ok"
    assert result["searched"] is True
    assert result["results"] == []
    assert result["count"] == 0
    assert result["scope"]["excluded_undated_count"] == 2
    assert result["scope"]["undated_policy"] == "excluded_from_time_scope"


@pytest.mark.asyncio
async def test_undated_allowed_only_without_scope_and_relative_dates_are_labeled(mock_provider):
    mock_provider["payload"] = {"organic_results": [
        {"title": "Undated", "source": {"name": "gov.cn", "url": "https://agency.gov.cn"}},
        {"title": "Relative", "link": "https://media.test/relative", "date": "2 hours ago"},
    ]}
    result = await executors.web_search(None, query="release")
    assert result["count"] == 2
    undated, relative = result["results"]
    assert undated["source_domain"] == ""
    assert undated["source_quality"] == "unassessed"
    assert undated["published_at"] == ""
    assert undated["date_source"] is None
    assert undated["eligible_for_time_scope"] is None
    assert relative["published_at"] == (NOW - timedelta(hours=2)).isoformat()
    assert relative["date_precision"] == "relative"
    assert result["scope"]["excluded_undated_count"] == 0
    assert result["scope"]["provider_time_filter"] == {}
    recent = await executors.web_search(None, query="release", days=7)
    assert recent["count"] == 1
    assert recent["results"][0]["title"] == "Relative"
    assert recent["scope"]["excluded_undated_count"] == 1


@pytest.mark.parametrize("url,quality", [
    ("https://agency.gov/release", "official_domain"),
    ("https://agency.gov.cn/release", "official_domain"),
    ("https://agency.gov.cn.evil.test/release", "unassessed"),
    ("https://notgov.cn/release", "unassessed"),
    ("https://media.test/article?source=agency.gov", "unassessed"),
    ("https://agency.gov@evil.test/release", "unassessed"),
    ("gov.cn", "unassessed"), ("https://[bad", "unassessed"), ("", "unassessed"),
])
def test_quality_uses_url_domain_not_media_claims(url, quality):
    assert executors._source_quality(url)["source_quality"] == quality


@pytest.mark.asyncio
async def test_web_dedup_keeps_attribution_and_does_not_infer_identity_from_snippets(mock_provider):
    mock_provider["payload"] = {"organic_results": [
        {"title": "Release", "link": "https://media.test/story#top", "source": "媒体 A", "snippet": "Shared"},
        {"title": "Release", "link": "https://media.test/story#body", "source": {"name": "媒体 A"}, "snippet": "Updated"},
        {"title": "Release", "link": "https://other.test/story", "source": "媒体 B", "snippet": "Shared"},
    ]}
    result = await executors.web_search(None, query="release", limit=2)
    assert result["count"] == 2
    assert result["scope"]["duplicates_removed"] == 1
    assert result["results"][0]["duplicate_count"] == 1
    assert len(result["results"][0]["source_attributions"]) == 2
    assert result["results"][1]["source"] == "媒体 B"


@pytest.mark.asyncio
@pytest.mark.parametrize("arguments", [
    {"query": " "}, {"limit": 0}, {"limit": True}, {"days": 0}, {"days": True}, {"days": "7"},
    {"start_date": "2026-02-30"}, {"end_date": "yesterday"},
    {"start_date": "2026-11-20", "end_date": "2026-11-19"},
    {"days": 7, "end_date": "2020-01-01"},
])
async def test_invalid_web_arguments_do_not_search_or_drop_filters(mock_provider, arguments):
    result = await executors.web_search(None, **{"query": "release", **arguments})
    assert_actionable_error(result, "invalid_arguments")
    assert mock_provider["clients"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("failure,error", [
    ("timeout", "timeout"), ("http", "http_401"), ("network", "network_error"),
    ("unexpected", "invalid_response"), ("json", "invalid_response"),
    ("provider", "provider_error"), ("malformed", "invalid_response"),
])
async def test_web_failures_are_safe_actionable_and_not_empty_searches(mock_provider, failure, error):
    if failure == "timeout":
        mock_provider["exception"] = httpx.ReadTimeout(f"timeout https://search.test/?api_key={FAKE_KEY}")
    elif failure == "network":
        mock_provider["exception"] = httpx.ConnectError(f"connection failed {FAKE_KEY}")
    elif failure == "unexpected":
        mock_provider["exception"] = RuntimeError(FAKE_KEY)
    elif failure == "http":
        mock_provider.update(status=401, payload={"error": FAKE_KEY})
    elif failure == "json":
        mock_provider["body"] = f"not JSON {FAKE_KEY}"
    elif failure == "provider":
        mock_provider["payload"] = {"error": f"invalid key {FAKE_KEY}"}
    else:
        mock_provider["payload"] = {"organic_results": FAKE_KEY}
    result = await executors.web_search(None, query="release", days=7)
    assert_actionable_error(result, "tool_failed")
    assert result["error"] == error
    assert result["scope"]["days"] == 7
    assert len(mock_provider["requests"]) == 1


@pytest.mark.asyncio
async def test_bing_json_error_is_failure_even_with_http_200(monkeypatch, mock_provider):
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", "bing")
    mock_provider["payload"] = {"errors": [{"code": "Denied", "message": FAKE_KEY}]}
    result = await executors.web_search(None, query="release")
    assert_actionable_error(result, "tool_failed")
    assert result["error"] == "provider_error"


def test_tool_definition_exposes_date_contract_without_executor_default():
    tool = next(item["function"] for item in TOOL_DEFINITIONS if item["function"]["name"] == "web_search")
    properties = tool["parameters"]["properties"]
    assert {"days", "start_date", "end_date"} <= properties.keys()
    assert properties["days"]["minimum"] == 1
    assert "default" not in properties["days"]
    assert "service supplies days=7" in tool["description"]
    assert "not_configured" in tool["description"]


@pytest.fixture
def qwen_provider(monkeypatch, mock_provider):
    monkeypatch.setattr(executors.settings, "LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode")
    monkeypatch.setattr(executors.settings, "LLM_MODEL", "qwen-plus")
    monkeypatch.setattr(executors.settings, "LLM_API_KEY", "fake-qwen-key")
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_API_KEY", "")
    mock_provider["payload"] = {"output": {"search_info": {"search_results": [
        {"title": "候选新闻", "url": "https://example.test/report", "site_name": "原始来源"},
    ]}, "choices": [{"message": {"content": "模型生成的夸大断言：利润翻倍。"}}]}, "usage": {"total_tokens": 20}}
    return mock_provider


def test_qwen_reuses_model_key_only_for_supported_direct_endpoint(monkeypatch, qwen_provider):
    assert executors.web_search_available()
    assert executors._web_provider() == "dashscope"
    monkeypatch.setattr(executors.settings, "LLM_BASE_URL", "https://proxy.example.test/compatible-mode")
    assert not executors.web_search_available()
    monkeypatch.setattr(executors.settings, "WEB_SEARCH_PROVIDER", "disabled")
    assert not executors.web_search_available()


@pytest.mark.asyncio
async def test_qwen_uses_native_sources_and_original_pages_not_model_summary(monkeypatch, qwen_provider):
    from unittest.mock import AsyncMock
    page = {"title": "原站标题", "url": "https://example.test/report", "content_excerpt": "这是原始网页中的报道文本。",
            "source": "原站媒体", "published_at_raw": "2026-11-19T12:00:00Z"}
    fetch = AsyncMock(return_value=page)
    monkeypatch.setattr(executors, "fetch_web_evidence", fetch)
    result = await executors.web_search(None, query="AI新闻", days=7)
    assert result["status"] == "ok" and result["count"] == 1
    assert result["scope"]["provider"] == "dashscope"
    assert result["results"][0]["content_excerpt"] == page["content_excerpt"]
    assert result["results"][0]["published_at"] == "2026-11-19T12:00:00+00:00"
    assert "利润翻倍" not in json.dumps(result, ensure_ascii=False)
    request = qwen_provider["requests"][0]
    assert request.url.path == "/api/v1/services/aigc/text-generation/generation"
    assert request.headers["authorization"] == "Bearer fake-qwen-key"
    payload = json.loads(request.content)
    assert payload["parameters"]["enable_search"] is True
    assert payload["parameters"]["search_options"]["enable_source"] is True
    assert payload["parameters"]["search_options"]["freshness"] == 7
    fetch.assert_awaited_once_with("https://example.test/report")


@pytest.mark.asyncio
@pytest.mark.parametrize("date, counter", [(None, "excluded_undated_count"), ("2020-01-01", "excluded_out_of_range_count")])
async def test_qwen_never_treats_unknown_or_old_pages_as_recent(monkeypatch, qwen_provider, date, counter):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(executors, "fetch_web_evidence", AsyncMock(return_value={
        "title": "旧消息", "url": "https://example.test/report", "content_excerpt": "原站正文。", "published_at_raw": date,
    }))
    result = await executors.web_search(None, query="AI新闻", days=7)
    assert result["status"] == "ok"
    assert result["count"] == 0
    assert result["scope"][counter] == 1


@pytest.mark.asyncio
async def test_qwen_source_failure_is_not_empty_search(monkeypatch, qwen_provider):
    from unittest.mock import AsyncMock
    monkeypatch.setattr(executors, "fetch_web_evidence", AsyncMock(side_effect=ValueError("unsafe URL")))
    result = await executors.web_search(None, query="AI新闻", days=7)
    assert result["status"] == "tool_failed"
    assert result["error"] == "source_fetch_failed"
    assert result["scope"]["failed_fetch_count"] == 1


@pytest.mark.asyncio
async def test_qwen_partial_fetch_failure_plus_date_exclusion_is_not_empty_success(monkeypatch, qwen_provider):
    from unittest.mock import AsyncMock
    qwen_provider["payload"]["output"]["search_info"]["search_results"].append({"url": "https://example.test/old", "title": "旧报道"})
    monkeypatch.setattr(executors, "fetch_web_evidence", AsyncMock(side_effect=[ValueError("blocked"), {
        "title": "旧报道", "url": "https://example.test/old", "content_excerpt": "旧报道正文", "published_at_raw": "2020-01-01",
    }]))
    result = await executors.web_search(None, query="AI新闻", days=7)
    assert result["status"] == "tool_failed"
    assert result["scope"]["failed_fetch_count"] == 1
    assert result["scope"]["excluded_out_of_range_count"] == 1


@pytest.mark.asyncio
async def test_qwen_generated_answer_without_source_metadata_cannot_be_evidence(qwen_provider):
    qwen_provider["payload"] = {"output": {"choices": [{"message": {"content": "已核实。[1]"}}]}}
    result = await executors.web_search(None, query="AI新闻")
    assert result["status"] == "tool_failed"
    assert result["error"] == "missing_search_sources"
    assert result["results"] == []
