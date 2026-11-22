"""Local search regressions against conftest's fresh SQLite database."""

from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

from app.agent.tools import executors
from app.agent.tools.executors import get_latest_news, search_local_news
from app.models.category import Category
from app.models.news import News
from app.models.source import Source


HEADLINE = "Anthropic向加拿大提交IPO招股说明书"
WIRE_HEADLINE = f"财联社11月19日讯，{HEADLINE}"
SCREENSHOT_QUESTION = (
    f"请检索与「{WIRE_HEADLINE}」相关的新闻，梳理背景、区分事实与分析，"
    "并给出可核对的引用。若没有查到，请明确说明。"
)


@pytest_asyncio.fixture
async def news_factory(db_session):
    """Small shared fixture for search, service and API tests; never copies live data."""
    source = Source(name="财联社（测试）", source_type="rss", enabled=True)
    category = Category(name="科技", slug="technology")
    db_session.add_all([source, category])
    await db_session.flush()
    serial = 0

    async def create(title=HEADLINE, **overrides):
        nonlocal serial
        serial += 1
        values = dict(
            source_id=source.id,
            category_id=category.id,
            title=title,
            summary=None,
            content=None,
            original_url=f"https://example.test/news/{serial}",
            published_at=datetime(2026, 11, 19, 12, tzinfo=timezone.utc),
            collected_at=datetime(2026, 11, 20, tzinfo=timezone.utc),
            status="published",
            language="zh",
        )
        values.update(overrides)
        article = News(**values)
        db_session.add(article)
        await db_session.flush()
        return article

    return create


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "keyword, fields, mode",
    [
        (WIRE_HEADLINE, {"title": WIRE_HEADLINE}, "exact_title"),
        (f"请帮我核查：「{WIRE_HEADLINE}」", {"title": HEADLINE}, "exact_title"),
        (HEADLINE, {"title": f"市场快讯：{HEADLINE}，详情待核实"}, "phrase"),
        (HEADLINE, {"title": "北美市场观察", "summary": HEADLINE}, "phrase"),
        (
            HEADLINE,
            {"title": "北美市场观察", "content": f"<p>{'背景。' * 250}{HEADLINE}</p>"},
            "phrase",
        ),
    ],
    ids=["exact-wire-title", "noise-normalized", "title-phrase", "summary-only", "content-only"],
)
async def test_search_matches_public_full_text(db_session, news_factory, keyword, fields, mode):
    target = await news_factory(**fields)
    # Nonpublic exact titles must not hide a public summary/content match.
    await news_factory(title=HEADLINE, status="draft")
    await news_factory(title=HEADLINE, status="rejected")

    result = await search_local_news(db_session, keyword=keyword)

    assert result["status"] == "ok"
    assert result["searched"] is True
    assert result["match_mode"] == mode
    assert result["count"] == 1
    assert [item["id"] for item in result["articles"]] == [target.id]
    assert result["articles"][0]["match_mode"] == mode
    assert result["articles"][0]["url"] == target.original_url
    assert result["related_candidates"] == []
    assert result["scope"]["normalized_phrase"] == HEADLINE
    assert result["scope"]["fields"] == ["title", "summary", "content"]
    assert result["scope"]["statuses"] == ["published", "archived"]
    assert result["attempted_modes"] == ["exact_title"] + (["phrase"] if mode == "phrase" else [])
    if "content" in fields:
        assert HEADLINE in result["articles"][0]["content_excerpt"]
        assert "<p>" not in result["articles"][0]["content_excerpt"]


@pytest.mark.asyncio
@pytest.mark.parametrize("status", ["published", "archived"])
async def test_default_age_is_unlimited_but_explicit_days_are_honored(db_session, news_factory, status):
    target = await news_factory(
        status=status,
        published_at=datetime.now(timezone.utc) - timedelta(days=800),
    )

    result = await search_local_news(db_session, keyword=HEADLINE)
    assert [item["id"] for item in result["articles"]] == [target.id]
    assert result["scope"]["days"] is None
    assert result["scope"]["date_from"] is None
    assert result["scope"]["date_before"] is None

    recent = await search_local_news(db_session, keyword=HEADLINE, days=30)
    assert recent["searched"] is True
    assert recent["count"] == recent["related_count"] == 0
    assert recent["scope"]["days"] == 30
    if status == "archived":
        latest = await get_latest_news(db_session)
        assert latest["headlines"] == []
        assert latest["scope"]["statuses"] == ["published"]


@pytest.mark.asyncio
async def test_all_terms_can_span_fields_without_becoming_an_exact_title(db_session, news_factory):
    target = await news_factory(
        title="Anthropic briefing", summary="加拿大市场", content="<p>IPO documentation</p>"
    )
    await news_factory(title="加拿大 IPO", published_at=datetime(2026, 11, 20, tzinfo=timezone.utc))

    result = await search_local_news(db_session, keyword="Anthropic 加拿大 IPO")

    assert result["match_mode"] == "all_terms"
    assert result["attempted_modes"] == ["exact_title", "phrase", "all_terms"]
    assert result["scope"]["terms"] == ["anthropic", "加拿大", "ipo"]
    assert [item["id"] for item in result["articles"]] == [target.id]
    assert "not target identity" in result["note"]
    assert result["related_candidates"] == []


@pytest.mark.asyncio
async def test_or_hits_are_candidates_not_target_articles(db_session, news_factory):
    first = await news_factory(title="Anthropic研究更新")
    second = await news_factory(title="加拿大 IPO 市场观察")

    result = await search_local_news(db_session, keyword="Anthropic 加拿大 IPO")

    assert result["searched"] is True
    assert result["match_mode"] == "related_candidates"
    assert result["attempted_modes"] == ["exact_title", "phrase", "all_terms", "related_candidates"]
    assert result["count"] == 0
    assert result["articles"] == []
    assert result["related_count"] == 2
    assert {item["id"] for item in result["related_candidates"]} == {first.id, second.id}
    assert all(item["match_mode"] == "related_candidates" for item in result["related_candidates"])
    assert all("citation_index" not in item for item in result["related_candidates"])


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "keyword, expanded", [("needle%literal", "needle-any-literal"), ("needle_literal", "needleXliteral"),
                           (r"needle\literal", "needleliteral")],
    ids=["percent", "underscore", "backslash"],
)
async def test_like_metacharacters_are_literal_in_every_fallback(db_session, news_factory, keyword, expanded):
    target = await news_factory(title="Literal bulletin", content=f"<p>prefix {keyword} suffix</p>")
    await news_factory(title="Other bulletin", content=f"<p>prefix {expanded} suffix</p>")

    result = await search_local_news(db_session, keyword=keyword)
    assert result["match_mode"] == "phrase"
    assert [item["id"] for item in result["articles"]] == [target.id]

    await db_session.delete(target)
    await db_session.flush()
    empty = await search_local_news(db_session, keyword=keyword)
    assert empty["status"] == "ok"
    assert empty["searched"] is True
    assert empty["match_mode"] == "none"
    assert empty["articles"] == empty["related_candidates"] == []
    assert empty["count"] == empty["related_count"] == 0
    assert empty["attempted_modes"][-1] == "related_candidates"


@pytest.mark.asyncio
async def test_unknown_category_is_validation_failure_not_zero_records(db_session, news_factory):
    await news_factory()

    result = await search_local_news(db_session, keyword=HEADLINE, category="missing-category")

    assert result["status"] == "invalid_category"
    assert result["searched"] is False
    assert result["error"]
    assert result["requested_category"] == "missing-category"
    assert result["available_categories"] == [{"slug": "technology", "name": "科技"}]
    assert "count" not in result
    assert "articles" not in result


@pytest.mark.asyncio
@pytest.mark.parametrize("category", ["technology", "科技"])
async def test_valid_category_slug_and_name_restrict_results(db_session, news_factory, category):
    target = await news_factory()
    await news_factory(category_id=None)

    result = await search_local_news(db_session, keyword=HEADLINE, category=category)

    assert [item["id"] for item in result["articles"]] == [target.id]
    assert result["scope"]["category"] == "technology"
    assert result["scope"]["requested_category"] == category


@pytest.mark.asyncio
async def test_explicit_utc_date_bounds_include_whole_end_day_and_collection_fallback(db_session, news_factory):
    start = datetime(2026, 11, 18, tzinfo=timezone.utc)
    end = datetime(2026, 11, 20, tzinfo=timezone.utc)
    first = await news_factory(published_at=start)
    last = await news_factory(published_at=end - timedelta(microseconds=1), status="archived")
    collected = await news_factory(published_at=None, collected_at=start + timedelta(hours=1))
    await news_factory(published_at=start - timedelta(microseconds=1))
    await news_factory(published_at=end)
    # An in-range collection date must not override an existing out-of-range publication date.
    await news_factory(published_at=start - timedelta(days=10), collected_at=start)

    result = await search_local_news(
        db_session, keyword=HEADLINE, start_date="2026-11-18", end_date="2026-11-19"
    )

    assert {item["id"] for item in result["articles"]} == {first.id, last.id, collected.id}
    assert result["scope"]["date_from"] == start.isoformat()
    assert result["scope"]["date_before"] == end.isoformat()
    assert result["scope"]["timezone"] == "UTC"
    assert result["scope"]["date_field"] == "coalesce(published_at,collected_at)"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "filters",
    [{"start_date": "2026-02-30"}, {"start_date": "2026-11-20", "end_date": "2026-11-19"}, {"days": 0}],
    ids=["invalid-calendar-date", "reversed-range", "invalid-days"],
)
async def test_invalid_dates_never_broaden_to_unlimited_search(db_session, news_factory, filters):
    await news_factory()

    result = await search_local_news(db_session, keyword=HEADLINE, **filters)

    assert result["status"] == "invalid_arguments"
    assert result["searched"] is False
    assert result["error"]
    assert "articles" not in result


@pytest.mark.asyncio
async def test_relative_days_have_current_upper_bound_and_intersect_dates(db_session, news_factory, monkeypatch):
    now = datetime(2026, 11, 20, 12, tzinfo=timezone.utc)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(executors, "datetime", Clock)
    target = await news_factory(published_at=now - timedelta(days=1))
    await news_factory(published_at=now + timedelta(seconds=1))
    await news_factory(published_at=None, collected_at=now + timedelta(days=1))
    await news_factory(published_at=now - timedelta(days=8))
    await news_factory(published_at=now - timedelta(days=3))

    result = await search_local_news(db_session, days=7, start_date="2026-11-19", end_date="2026-11-30")
    assert [item["id"] for item in result["articles"]] == [target.id]
    assert result["scope"]["date_before"] == now.isoformat()
    assert result["scope"]["date_from"] == "2026-11-19T00:00:00+00:00"
    bounded = await search_local_news(db_session, days=7, end_date="2026-11-18")
    assert bounded["scope"]["date_before"] == "2026-11-19T00:00:00+00:00"
    assert bounded["scope"]["date_from"] == "2026-11-13T12:00:00+00:00"
    assert bounded["count"] == 1


@pytest.mark.asyncio
async def test_ranking_relevance_then_explainable_quality_then_time(db_session, news_factory):
    government = Source(name="测试官方来源", source_type="rss", base_url="https://agency.gov")
    db_session.add(government)
    await db_session.flush()
    strong = await news_factory(
        title="alpha progress beta", published_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
    )
    official = await news_factory(
        title="alpha update", summary="beta growth 5%", source_id=government.id,
        original_url="https://agency.gov/releases/1", published_at=datetime(2021, 1, 1, tzinfo=timezone.utc),
    )
    newer = await news_factory(title="alpha update", summary="beta growth 6%")
    older = await news_factory(
        title="alpha update", summary="beta growth 7%", published_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    weak = await news_factory(
        title="Economic update", summary="beta and alpha", source_id=government.id,
        original_url="https://agency.gov/releases/2",
    )
    result = await search_local_news(db_session, keyword="alpha beta")
    assert result["match_mode"] == "all_terms"
    assert [item["id"] for item in result["articles"]] == [strong.id, official.id, newer.id, older.id, weak.id]
    assert result["articles"][1]["source_quality"] == "official_domain"
    assert "not independent verification" in result["articles"][1]["quality_basis"]
    assert result["articles"][0]["source_quality"] == "unassessed"
    assert result["scope"]["ranking"][:3] == ["match_mode", "term_score", "source_quality"]


@pytest.mark.asyncio
async def test_duplicate_reports_keep_distinct_source_attributions(db_session, news_factory):
    government = Source(name="测试原始公告", source_type="rss")
    db_session.add(government)
    await db_session.flush()
    first = await news_factory(summary="数字为 5%", content="<p>完整事实 A</p>")
    official = await news_factory(
        summary="数字为 5%", content="<div>完整事实 A</div>", source_id=government.id,
        original_url="https://agency.gov.cn/report", published_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
    )
    conflict = await news_factory(summary="数字为 5%", content="<p>完整事实 B，否认上述说法</p>")
    result = await search_local_news(db_session, keyword=HEADLINE)
    assert result["count"] == 2
    assert result["scope"]["duplicates_removed"] == 1
    merged = result["articles"][0]
    assert merged["id"] == official.id
    assert merged["duplicate_count"] == 1
    assert merged["source_count"] == 2
    assert {item["id"] for item in merged["source_attributions"]} == {first.id, official.id}
    assert result["articles"][1]["id"] == conflict.id
    assert result["articles"][1]["duplicate_count"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("field", ["summary", "content"])
async def test_dedup_compares_full_text_not_only_displayed_excerpts(db_session, news_factory, field):
    shared = "共同背景。" * 200
    first = await news_factory(**{field: shared + "实际增长 5%"})
    second = await news_factory(**{field: shared + "实际下降 5%"})
    result = await search_local_news(db_session, keyword=HEADLINE)
    assert {item["id"] for item in result["articles"]} == {first.id, second.id}
    assert result["scope"]["duplicates_removed"] == 0


@pytest.mark.asyncio
async def test_same_titles_without_body_or_summary_are_not_duplicates(db_session, news_factory):
    first = await news_factory(original_url=None)
    second = await news_factory(original_url=None)
    result = await search_local_news(db_session, keyword=HEADLINE)
    assert {item["id"] for item in result["articles"]} == {first.id, second.id}


@pytest.mark.asyncio
async def test_same_url_ignores_fragment_but_preserves_query_identity(db_session, news_factory):
    first = await news_factory(original_url="https://example.test/article#top", summary="Version A")
    second = await news_factory(original_url="https://example.test/article#body", summary="Version B")
    other = await news_factory(original_url="https://example.test/article?edition=2", summary="Version C")
    result = await search_local_news(db_session, keyword=HEADLINE)
    assert result["count"] == 2
    merged = next(item for item in result["articles"] if item["duplicate_count"])
    assert {item["id"] for item in merged["source_attributions"]} == {first.id, second.id}
    assert other.id in {item["id"] for item in result["articles"]}


@pytest.mark.asyncio
async def test_candidate_pool_fills_limit_after_deduplication(db_session, news_factory):
    independent = await news_factory(summary="不同事实", published_at=datetime(2020, 1, 1, tzinfo=timezone.utc))
    for _ in range(8):
        await news_factory(summary="相同事实", content="完整正文")
    result = await search_local_news(db_session, keyword=HEADLINE, limit=2)
    assert result["count"] == 2
    assert result["articles"][0]["duplicate_count"] == 7
    assert result["articles"][1]["id"] == independent.id
    assert result["scope"]["candidate_count"] == 9
    assert result["scope"]["candidate_limit"] > result["scope"]["limit"]


@pytest.mark.asyncio
async def test_deduplicated_related_reports_still_are_not_target_articles(db_session, news_factory):
    for _ in range(2):
        await news_factory(title="Anthropic研究更新", summary="相同事实")
    result = await search_local_news(db_session, keyword="Anthropic 加拿大 IPO")
    assert result["match_mode"] == "related_candidates"
    assert result["articles"] == []
    assert result["count"] == 0
    assert result["related_count"] == 1
    assert result["related_candidates"][0]["duplicate_count"] == 1
    assert "citation_index" not in result["related_candidates"][0]
