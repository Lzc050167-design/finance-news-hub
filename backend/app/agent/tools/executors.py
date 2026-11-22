"""Tool execution implementations for the News Agent.

Each function receives parsed arguments and an AsyncSession, and returns
a dict that will be serialised back to the LLM as the tool result."""

import asyncio
import re
from datetime import date, datetime, time, timedelta, timezone
from math import ceil
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agent.tools.web_evidence import fetch_web_evidence
from app.core.config import settings
from app.core.database import escape_like
from app.core.logging import logger
from app.models.category import Category
from app.models.news import News
from app.models.source import Source


MAX_KEYWORD_LENGTH = 1000
MAX_TOKEN_TEXT = 256
MAX_SEARCH_TERMS = 24
MAX_DAYS = 36500
# A wire-service dateline is part of a pasted headline, not a requested date filter.
_DATELINE = re.compile(
    r"^[\s【\[]*财联社\s*(?:\d{4}年)?\d{1,2}月\d{1,2}日"
    r"(?:\s*\d{1,2}:\d{2})?\s*(?:电|讯)?[\s，,：:。】\]]*"
)
_NOISE = re.compile(
    r"请帮我|帮我|请问|这条新闻|这篇新闻|这则新闻|这条|这篇|这则|"
    r"财联社|新闻|核查|核实|查找|搜索|分析|解读|是否属实|是真的吗|关于|一下|请|的"
)
_EN_STOP = {"the", "a", "an", "and", "or", "of", "please", "news", "search", "verify"}


def _invalid(message: str) -> dict[str, Any]:
    return {"status": "invalid_arguments", "error": message, "searched": False}


def _valid_int(value: Any, maximum: int) -> bool:
    return type(value) is int and 1 <= value <= maximum


def _normalize_query(keyword: str) -> str:
    text = keyword.strip()
    quoted = re.search(r'「([^」]+)」|“([^”]+)”|《([^》]+)》|"([^"\n]+)"', text)
    if quoted and not _NOISE.sub("", text[:quoted.start()]).strip(" ：:，,"):
        text = next(group for group in quoted.groups() if group is not None)
    text = re.sub(
        r"^(?:(?:请帮我|帮我|请问|请|核查|核实|查找|搜索|分析|解读|一下|这条|这篇|这则|新闻|标题)\s*[：:，,]?\s*)+",
        "", text,
    )
    text = _DATELINE.sub("", text)
    return text.strip(' \n\t「」“”《》"：:，,。！？!?')


def _search_terms(text: str) -> tuple[list[str], bool]:
    """Bounded, dependency-free fallback; long Chinese runs use overlapping bigrams."""
    tokens: list[str] = []
    for word in re.findall(r"[A-Za-z0-9_%\\.+-]+|[\u4e00-\u9fff]+", text[:MAX_TOKEN_TEXT]):
        if re.fullmatch(r"[\u4e00-\u9fff]+", word):
            for part in _NOISE.split(word):
                if 2 <= len(part) <= 6:
                    tokens.append(part)
                elif len(part) > 6:
                    tokens.extend(part[i:i + 2] for i in range(len(part) - 1))
        elif word.casefold() not in _EN_STOP and word.strip(".+-"):
            tokens.append(word.casefold())
    unique = list(dict.fromkeys(tokens))
    return unique[:MAX_SEARCH_TERMS], len(text) > MAX_TOKEN_TEXT or len(unique) > MAX_SEARCH_TERMS


async def _available_categories(session: AsyncSession) -> list[dict[str, str]]:
    result = await session.execute(select(Category).order_by(Category.name, Category.slug))
    return [{"slug": c.slug, "name": c.name} for c in result.scalars().all()]


async def _resolve_category(session: AsyncSession, category: Any) -> tuple[str | None, dict | None]:
    if category is None:
        return None, None
    if not isinstance(category, str) or not category.strip() or len(category) > 50:
        return None, _invalid("category must be a non-empty database slug or name (max 50 characters)")
    available = await _available_categories(session)
    for item in available:
        if category.strip() in (item["slug"], item["name"]):
            return item["slug"], None
    return None, {
        "status": "invalid_category", "error": "Unknown category; no news query was executed.",
        "searched": False, "requested_category": category, "available_categories": available,
    }


def _contains(column: Any, term: str) -> Any:
    return column.ilike(f"%{escape_like(term)}%", escape="\\")


def _term_match(term: str) -> Any:
    return or_(*(_contains(column, term) for column in (News.title, News.summary, News.content)))


def _score(terms: list[str]) -> Any:
    # One title hit outranks all possible summary/content hits; likewise summary > content.
    base = len(terms) + 1
    return sum(case(
        (_contains(News.title, term), base * base),
        (_contains(News.summary, term), base),
        (_contains(News.content, term), 1), else_=0,
    ) for term in terms)


def _url_identity(url: Any) -> tuple[str, str]:
    """Use actual HTTP URLs, never publisher labels/snippets, as domain evidence."""
    if not isinstance(url, str):
        return "", ""
    try:
        parsed = urlsplit(url.strip())
        domain = (parsed.hostname or "").lower().removesuffix(".")
        if parsed.scheme not in ("http", "https") or not domain or parsed.username or parsed.password:
            return "", ""
        labels = domain.split(".")
        if len(domain) > 253 or len(labels) < 2 or not all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels
        ):
            return "", ""
        port = parsed.port
        host = domain if port in (None, 80 if parsed.scheme == "http" else 443) else f"{domain}:{port}"
        # Fragments identify locations within one report. Preserve queries and paths:
        # stripping tracking-looking parameters can conflate different articles.
        return urlunsplit((parsed.scheme, host, parsed.path or "/", parsed.query, "")), domain
    except ValueError:
        return "", ""


def _source_quality(url: str, *, domain_source: str = "url") -> dict[str, str]:
    _, domain = _url_identity(url)
    # Source has no editorial/trust weight. Keep this deliberately narrow and explainable;
    # neither a government domain nor an ordinary media label verifies a report's claims.
    official = bool(domain) and any(domain.endswith(suffix) for suffix in (".gov", ".gov.cn", ".gov.uk"))
    return {
        "source_domain": domain,
        "source_quality": "official_domain" if official else "unassessed",
        "quality_basis": (
            f"Government domain from {domain_source}; possible first-party publication, not independent verification."
            if official else
            f"Domain from {domain_source}; no configured editorial quality weight or independent verification."
            if domain else "No reliable URL domain; source quality is unassessed."
        ),
    }


def _deduplicate(entries: list[tuple[dict[str, Any], tuple[str, ...] | None]]) -> list[dict[str, Any]]:
    """Collapse URL duplicates or conservative full-text fingerprints, preserving attribution."""
    groups: list[dict[str, Any]] = []
    by_url: dict[str, dict[str, Any]] = {}
    by_text: dict[tuple[str, ...], dict[str, Any]] = {}
    for article, fingerprint in entries:
        url, _ = _url_identity(article["url"])
        existing = by_url.get(url) if url else None
        if existing is None and fingerprint:
            existing = by_text.get(fingerprint)
        attribution = {key: article[key] for key in (
            "id", "source_id", "source", "source_domain", "url", "published_at"
        ) if key in article}
        if existing is None:
            existing = article
            existing["duplicate_count"] = 0
            existing["source_attributions"] = [attribution]
            groups.append(existing)
        else:
            existing["duplicate_count"] += 1
            existing["source_attributions"].append(attribution)
        if url:
            by_url[url] = existing
        if fingerprint:
            by_text[fingerprint] = existing
    for article in groups:
        article["source_count"] = len({
            ("id", item["source_id"]) if item.get("source_id") is not None else
            ("source", item.get("source_domain") or item.get("source") or item["url"])
            for item in article["source_attributions"]
        })
    return groups


def _news_fingerprint(news: News) -> tuple[str, ...] | None:
    # Compare complete summary AND body, not truncated excerpts or title alone. A missing
    # body must not make two conflicting reports with the same headline duplicates.
    title = " ".join(news.title.split())
    summary = " ".join((news.summary or "").split())
    body = " ".join(BeautifulSoup(news.content or "", "html.parser").get_text(" ", strip=True).split())
    return (title, summary, body) if title and (summary or body) else None


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _article(news: News, mode: str, terms: list[str]) -> dict[str, Any]:
    body = BeautifulSoup(news.content or "", "html.parser").get_text(" ", strip=True)
    positions = [body.casefold().find(term.casefold()) for term in terms]
    start = max(0, min((pos for pos in positions if pos >= 0), default=0) - 100)
    excerpt = body[start:start + 500]
    return {
        "id": news.id, "title": news.title, "summary": (news.summary or "")[:300],
        "content_excerpt": ("…" if start else "") + excerpt + ("…" if start + 500 < len(body) else ""),
        "source": news.source.name if news.source else "",
        "source_id": news.source_id,
        **_source_quality(
            news.original_url or (news.source.base_url if news.source else "") or "",
            domain_source="original_url" if news.original_url else "source.base_url",
        ),
        "date_source": "published_at" if news.published_at else "collected_at",
        "category": news.category.name if news.category else "",
        "published_at": news.published_at.isoformat() if news.published_at else "",
        "collected_at": news.collected_at.isoformat() if news.collected_at else "",
        "url": news.original_url or "", "match_mode": mode,
    }


def _calendar_bound(value: str | None, *, end: bool = False) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Dates must use YYYY-MM-DD")
    day = date.fromisoformat(value)
    return datetime.combine(day, time.min, tzinfo=timezone.utc) + timedelta(days=int(end))


def _date_bounds(
    days: int | None, start_date: str | None, end_date: str | None, now: datetime,
) -> tuple[datetime | None, datetime | None]:
    lower = _calendar_bound(start_date)
    upper = _calendar_bound(end_date, end=True)
    if lower and upper and lower >= upper:
        raise ValueError("start_date must not be after end_date")
    if days is not None:
        cutoff = now - timedelta(days=days)
        lower = max(lower, cutoff) if lower else cutoff
        upper = min(upper, now) if upper else now
    if lower and upper and lower >= upper:
        raise ValueError("The requested date filters do not overlap")
    return lower, upper


async def search_local_news(
    session: AsyncSession,
    keyword: str | None = None,
    category: str | None = None,
    days: int | None = None,
    limit: int = 10,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Search public articles, without an implicit age limit. OR hits are not target matches."""
    if not _valid_int(limit, 20):
        return _invalid("limit must be an integer between 1 and 20")
    if days is not None and not _valid_int(days, MAX_DAYS):
        return _invalid(f"days must be an integer between 1 and {MAX_DAYS}, or omitted")
    if keyword is not None and (not isinstance(keyword, str) or not keyword.strip() or len(keyword) > MAX_KEYWORD_LENGTH):
        return _invalid(f"keyword must be non-empty text of at most {MAX_KEYWORD_LENGTH} characters")
    try:
        lower, upper = _date_bounds(days, start_date, end_date, datetime.now(timezone.utc))
    except (ValueError, OverflowError):
        return _invalid("Invalid date range; use valid YYYY-MM-DD dates")

    phrase = _normalize_query(keyword) if keyword is not None else ""
    terms, truncated = _search_terms(phrase)
    if keyword is not None and (not phrase or not _NOISE.sub("", phrase).strip()):
        return _invalid("No meaningful search terms; provide a title or specific keywords")
    slug, error = await _resolve_category(session, category)
    if error:
        return error
    candidate_limit = max(50, limit * 5)
    scope = {
        "statuses": ["published", "archived"], "fields": ["title", "summary", "content"],
        "category": slug, "requested_category": category, "days": days,
        "start_date": start_date, "end_date": end_date,
        "date_field": "coalesce(published_at,collected_at)", "timezone": "UTC",
        "date_from": lower.isoformat() if lower else None,
        "date_before": upper.isoformat() if upper else None, "limit": limit,
        "keyword": keyword, "normalized_phrase": phrase, "terms": terms,
        "token_fallback_truncated": truncated,
        "ranking": ["match_mode", "term_score", "source_quality", "timestamp", "id"],
        "quality_policy": "Official URL domains first on relevance ties; other sources unassessed, not verified.",
        "candidate_limit": candidate_limit, "candidate_count": 0, "duplicates_removed": 0,
        "deduplication": "same URL (ignoring fragment), or same title AND full summary/body; not title alone",
        "ranking_scope": "expanded candidate pool; not an exhaustive database-wide quality ranking",
    }
    timestamp = func.coalesce(News.published_at, News.collected_at)
    stmt = select(News).options(selectinload(News.source), selectinload(News.category)).where(
        News.status.in_(("published", "archived"))
    )
    if slug is not None:
        stmt = stmt.where(News.category.has(slug=slug))
    if lower:
        stmt = stmt.where(timestamp >= lower)
    if upper:
        stmt = stmt.where(timestamp < upper)

    if keyword is None:
        phases = [("browse", None)]
    else:
        phases = [
            ("exact_title", or_(func.lower(News.title) == keyword.strip().lower(), func.lower(News.title) == phrase.lower())),
            ("phrase", _term_match(phrase)),
        ]
        if terms:
            phases.extend([
                ("all_terms", and_(*(_term_match(term) for term in terms))),
                ("related_candidates", or_(*(_term_match(term) for term in terms))),
            ])
    attempted = []
    for mode, predicate in phases:
        attempted.append(mode)
        query = stmt.where(predicate) if predicate is not None else stmt
        relevance = _score(terms) if terms else None
        if relevance is not None:
            query = query.add_columns(relevance.label("relevance_score")).order_by(relevance.desc())
        result = await session.execute(query.order_by(timestamp.desc(), News.id.desc()).limit(candidate_limit))
        rows = result.all()
        if rows:
            ranked = []
            for row in rows:
                news = row[0]
                article = _article(news, mode, terms)
                article["relevance_score"] = row[1] if relevance is not None else 0
                ranked.append((news, article))
            ranked.sort(key=lambda pair: (
                pair[1]["relevance_score"], pair[1]["source_quality"] == "official_domain",
                _utc(pair[0].published_at or pair[0].collected_at), pair[0].id,
            ), reverse=True)
            unique = _deduplicate([(article, _news_fingerprint(news)) for news, article in ranked])
            scope.update(candidate_count=len(rows), duplicates_removed=len(rows) - len(unique))
            articles = unique[:limit]
            related = mode == "related_candidates"
            return {
                "status": "ok", "searched": True, "scope": scope, "match_mode": mode,
                "attempted_modes": attempted, "articles": [] if related else articles,
                "count": 0 if related else len(articles),
                "related_candidates": articles if related else [],
                "related_count": len(articles) if related else 0,
                "note": "OR matches are related candidates only, not the requested article." if related else
                        "AND covers only scope.terms, not target identity. A matching report is not independent verification of the event.",
            }
    return {
        "status": "ok", "searched": True, "scope": scope, "match_mode": "none",
        "attempted_modes": attempted, "articles": [], "count": 0,
        "related_candidates": [], "related_count": 0,
    }


async def get_latest_news(
    session: AsyncSession,
    category: str | None = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Get only published headlines; validate categories against the same database list."""
    if not _valid_int(limit, 15):
        return _invalid("limit must be an integer between 1 and 15")
    slug, error = await _resolve_category(session, category)
    if error:
        return error
    stmt = select(News).options(selectinload(News.source), selectinload(News.category)).where(
        News.status == "published"
    )
    if slug is not None:
        stmt = stmt.where(News.category.has(slug=slug))
    result = await session.execute(stmt.order_by(
        func.coalesce(News.published_at, News.collected_at).desc(), News.id.desc()
    ).limit(limit))
    headlines = [_article(news, "latest", []) for news in result.scalars().all()]
    return {
        "status": "ok", "searched": True, "headlines": headlines, "count": len(headlines),
        "scope": {"statuses": ["published"], "category": slug, "limit": limit,
                  "date_field": "coalesce(published_at,collected_at)"},
    }


async def get_news_sources(session: AsyncSession) -> dict[str, Any]:
    """List enabled sources and the actual database categories (not a static slug list)."""
    result = await session.execute(select(Source).where(Source.enabled == True).order_by(Source.name))
    sources = [{"name": s.name, "type": s.source_type, "url": s.base_url or ""} for s in result.scalars().all()]
    return {"sources": sources, "count": len(sources), "categories": await _available_categories(session)}


def _dashscope_endpoint() -> str | None:
    base = urlsplit(settings.LLM_BASE_URL)
    if (base.scheme == "https" and base.hostname in (
        "dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com", "dashscope-us.aliyuncs.com",
    ) and not base.username and not base.password and base.port in (None, 443)
            and settings.LLM_MODEL.startswith("qwen-plus") and settings.LLM_API_KEY):
        return f"https://{base.hostname}/api/v1/services/aigc/text-generation/generation"
    return None


def _web_provider() -> str:
    configured = (settings.WEB_SEARCH_PROVIDER or "").strip().lower()
    if configured == "dashscope" or (
        configured in ("", "serpapi") and not settings.WEB_SEARCH_API_KEY and _dashscope_endpoint()
    ):
        return "dashscope"
    return configured or "serpapi"


def web_search_available() -> bool:
    provider = _web_provider()
    if provider == "dashscope":
        return bool(_dashscope_endpoint())
    return bool((settings.WEB_SEARCH_API_KEY or "").strip()) and provider in ("serpapi", "bing")


def _web_error(status: str, error: str, message: str, action: str, scope: dict | None = None) -> dict[str, Any]:
    return {
        "status": status, "searched": False, "error": error, "message": message,
        "action": action, "results": [], "count": 0, "scope": scope or {},
    }


def _provider_time_filter(provider: str, lower: datetime | None, upper: datetime | None) -> dict[str, str]:
    if not lower and not upper:
        return {}
    # Provider filters have calendar-day granularity; exact UTC bounds are enforced below.
    last_day = (upper - timedelta(microseconds=1)).date() if upper else None
    if provider == "serpapi":
        parts = ["cdr:1"]
        if lower:
            parts.append(f"cd_min:{lower:%m/%d/%Y}")
        if last_day:
            parts.append(f"cd_max:{last_day:%m/%d/%Y}")
        return {"tbs": ",".join(parts)}
    # Represent open bounds without silently changing the requested scope to 'today'.
    first = lower.date() if lower else date.min
    last = last_day or date.max
    return {"freshness": f"{first.isoformat()}..{last.isoformat()}"}


def _parse_publication_date(value: Any, now: datetime) -> tuple[datetime | None, str]:
    if not isinstance(value, str) or not value.strip():
        return None, "unknown"
    text = value.strip()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
            return _calendar_bound(text), "day"
        if re.match(r"^\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}", text):
            return _utc(datetime.fromisoformat(text.replace("Z", "+00:00"))), "timestamp"
        relative = re.fullmatch(r"(\d+)\s+(second|minute|hour|day|week)s?\s+ago", text, re.IGNORECASE)
        if relative:
            seconds = {"second": 1, "minute": 60, "hour": 3600, "day": 86400, "week": 604800}
            return now - timedelta(seconds=int(relative[1]) * seconds[relative[2].lower()]), "relative"
        for pattern in ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%Y年%m月%d日"):
            try:
                return datetime.strptime(text, pattern).replace(tzinfo=timezone.utc), "day"
            except ValueError:
                continue
    except (ValueError, OverflowError):
        pass
    return None, "unknown"


def _publisher_name(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return _publisher_name(value.get("name") or value.get("title"))
    if isinstance(value, list):
        return ", ".join(filter(None, (_publisher_name(item) for item in value)))
    return ""


async def _dashscope_search(query: str, limit: int, scope: dict, lower: datetime | None, upper: datetime | None, now: datetime) -> dict:
    options: dict[str, Any] = {"forced_search": True, "enable_source": True, "search_strategy": "turbo"}
    if lower:
        age = max(1, ceil((now - lower).total_seconds() / 86400))
        freshness = next((days for days in (7, 30, 180, 365) if days >= age), None)
        if freshness:
            options["freshness"] = freshness
    scope.update(provider="dashscope", date_fields=["original_page.datePublished"],
                 date_policy="Publication metadata from the original page only; not model output or crawl time.",
                 provider_time_filter=options, failed_fetch_count=0)
    question = query + f"。仅检索发布时间在 UTC {lower.isoformat() if lower else '不限起始'} 至 {upper.isoformat() if upper else '不限结束'} 范围内的来源。"
    payload = {
        "model": settings.LLM_MODEL, "input": {"messages": [{"role": "user", "content": question}]},
        "parameters": {"enable_search": True, "search_options": options, "result_format": "message", "max_tokens": 512},
    }
    async with httpx.AsyncClient(timeout=45, trust_env=False) as client:
        response = await client.post(_dashscope_endpoint(), headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"}, json=payload)
        response.raise_for_status()
        data = response.json()
    output = data.get("output") if isinstance(data, dict) else None
    search_info = output.get("search_info") if isinstance(output, dict) else None
    results = search_info.get("search_results") if isinstance(search_info, dict) else None
    if not isinstance(results, list):
        return _web_error("tool_failed", "missing_search_sources", "千问未返回可核对的搜索来源，不能把模型回答当作检索证据。", "retry", scope)
    candidates = []
    seen = set()
    for item in results:
        if not isinstance(item, dict):
            continue
        url, _ = _url_identity(item.get("url"))
        if url and url not in seen:
            candidates.append(item)
            seen.add(url)
        if len(candidates) >= min(limit * 2, 10):
            break
    scope["candidate_count"] = len(candidates)
    semaphore = asyncio.Semaphore(4)

    async def read_source(item: dict) -> dict | None:
        try:
            async with semaphore:
                page = await fetch_web_evidence(item["url"])
        except (ValueError, httpx.HTTPError, TimeoutError, OSError):
            scope["failed_fetch_count"] += 1
            return None
        published, precision = _parse_publication_date(page.get("published_at_raw"), now)
        if lower or upper:
            if published is None:
                scope["excluded_undated_count"] += 1
                return None
            if (lower and published < lower) or (upper and published >= upper):
                scope["excluded_out_of_range_count"] += 1
                return None
        url = page["url"]
        return {
            "title": page.get("title") or item.get("title") or "未标注标题",
            "url": url, "content_excerpt": page["content_excerpt"],
            "source": page.get("source") or item.get("site_name") or urlsplit(url).hostname or "来源未标注",
            "published_at": published.isoformat() if published else "", "date_precision": precision,
            "date_source": "original_page" if published else None, "evidence_origin": "original_page",
            **_source_quality(url),
        }

    pages = [page for page in await asyncio.gather(*(read_source(item) for item in candidates)) if page]
    unique = _deduplicate([(page, None) for page in pages])
    scope["duplicates_removed"] = len(pages) - len(unique)
    if not pages and scope["failed_fetch_count"]:
        return _web_error("tool_failed", "source_fetch_failed", "千问已返回来源，但原始网页暂时无法安全读取；不能据此判断没有新闻。", "retry", scope)
    return {"status": "ok", "searched": True, "results": unique[:limit], "count": len(unique[:limit]),
            "scope": scope, "usage": data.get("usage", {})}


async def web_search(
    session: AsyncSession,
    query: str,
    limit: int = 5,
    days: int | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict[str, Any]:
    """Search only configured providers; undated hits cannot support a requested time range."""
    invalid_action = "请保留用户请求的范围，修正参数后重试；不要删除日期条件以扩大搜索范围。"
    if not isinstance(query, str) or not query.strip() or len(query) > MAX_KEYWORD_LENGTH:
        return _web_error("invalid_arguments", "invalid_query", "搜索词须为 1 至 1000 字符的非空文本。", invalid_action)
    if not _valid_int(limit, 10):
        return _web_error("invalid_arguments", "invalid_limit", "结果数量须为 1 至 10 的整数。", invalid_action)
    if days is not None and not _valid_int(days, MAX_DAYS):
        return _web_error("invalid_arguments", "invalid_days", "天数须为 1 至 36500 的整数。", invalid_action)
    now = datetime.now(timezone.utc)
    try:
        lower, upper = _date_bounds(days, start_date, end_date, now)
    except (ValueError, OverflowError):
        return _web_error("invalid_arguments", "invalid_dates", "日期须为有效 YYYY-MM-DD，且各时间条件须有交集。", invalid_action)

    provider = _web_provider()
    scoped = lower is not None or upper is not None
    candidate_limit = min(30, max(10, limit * 3))
    scope = {
        "provider": provider if provider in ("serpapi", "bing") else None,
        "query": query, "days": days, "start_date": start_date, "end_date": end_date,
        "date_from": lower.isoformat() if lower else None,
        "date_before": upper.isoformat() if upper else None, "timezone": "UTC",
        "reference_time": now.isoformat(), "limit": limit, "candidate_limit": candidate_limit,
        "date_fields": ["published_at", "date"] if provider == "serpapi" else ["datePublished"],
        "date_policy": "Provider publication dates only, not crawl times; unparseable dates count as undated. "
                       "Date-only values use UTC midnight; provider dates are not independently verified.",
        "undated_policy": "excluded_from_time_scope" if scoped else "allowed_without_time_evidence",
        "excluded_undated_count": 0, "excluded_out_of_range_count": 0,
        "candidate_count": 0, "duplicates_removed": 0,
        "ranking": "provider_relevance", "deduplication": "same URL (ignoring fragment); snippets are not full-text identity",
    }
    if not web_search_available():
        return _web_error(
            "not_configured", "web_search_not_configured", "联网搜索未配置或搜索提供商不受支持，尚未执行搜索。",
            "请管理员配置有效 API 密钥及 serpapi 或 bing 提供商；当前请使用本地资料，并说明无法联网核查。", scope,
        )

    time_filter = _provider_time_filter(provider, lower, upper)
    scope["provider_time_filter"] = time_filter
    try:
        if provider == "dashscope":
            return await _dashscope_search(query, limit, scope, lower, upper, now)
        async with httpx.AsyncClient(timeout=15) as client:
            if provider == "serpapi":
                resp = await client.get(
                    "https://serpapi.com/search.json",
                    params={"q": query, "api_key": settings.WEB_SEARCH_API_KEY, "num": candidate_limit, **time_filter},
                )
            else:
                resp = await client.get(
                    "https://api.bing.microsoft.com/v7.0/search",
                    headers={"Ocp-Apim-Subscription-Key": settings.WEB_SEARCH_API_KEY},
                    params={"q": query, "count": candidate_limit, **time_filter},
                )
            resp.raise_for_status()
            data = resp.json()
        if not isinstance(data, dict):
            raise ValueError("Invalid provider payload")
        # SerpAPI also uses its error field for a known successful Google zero-hit response.
        serp_empty = provider == "serpapi" and data.get("error") == "Google hasn't returned any results for this query."
        metadata = data.get("search_metadata") or {}
        provider_failed = isinstance(metadata, dict) and metadata.get("status") == "Error"
        if provider_failed or (data.get("error") and not serp_empty) or data.get("errors"):
            return _web_error(
                "tool_failed", "provider_error", "搜索提供商返回错误，未完成有效搜索。",
                "请稍后重试；若持续失败，请管理员检查提供商账户、密钥与配额。", scope,
            )
        raw = data.get("organic_results", []) if provider == "serpapi" else data.get("webPages", {}).get("value", [])
        if not isinstance(raw, list):
            raise ValueError("Invalid results payload")
        candidates = []
        scope["candidate_count"] = min(len(raw), candidate_limit)
        for rank, item in enumerate(raw[:candidate_limit], start=1):
            if not isinstance(item, dict):
                raise ValueError("Invalid result item")
            published, precision, date_source, raw_date = None, "unknown", None, None
            for field in scope["date_fields"]:
                parsed, parsed_precision = _parse_publication_date(item.get(field), now)
                if parsed is not None:
                    published, precision, date_source, raw_date = parsed, parsed_precision, field, item[field]
                    break
            if scoped:
                if published is None:
                    scope["excluded_undated_count"] += 1
                    continue
                if (lower and published < lower) or (upper and published >= upper):
                    scope["excluded_out_of_range_count"] += 1
                    continue
            url = item.get("link" if provider == "serpapi" else "url") or ""
            quality = _source_quality(url)
            source = _publisher_name(item.get("source")) or _publisher_name(item.get("publisher"))
            candidates.append(({
                "title": item.get("title" if provider == "serpapi" else "name", ""),
                "url": url, "snippet": item.get("snippet", ""),
                "source": source or quality["source_domain"], **quality,
                "published_at": published.isoformat() if published else "",
                "date_source": date_source, "date_raw": raw_date, "date_precision": precision,
                "eligible_for_time_scope": published is not None if scoped else None,
                "relevance_rank": rank,
            }, None))
        unique = _deduplicate(candidates)
        scope["duplicates_removed"] = len(candidates) - len(unique)
        results = unique[:limit]
        return {"status": "ok", "searched": True, "results": results, "count": len(results), "scope": scope}
    except httpx.TimeoutException:
        logger.warning("web_search: provider request timed out")
        return _web_error(
            "tool_failed", "timeout", "联网搜索超时，未完成搜索。",
            "请稍后保留原查询与时间范围重试；当前请说明联网核查暂不可用。", scope,
        )
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        logger.warning("web_search: provider HTTP {}", code)
        return _web_error(
            "tool_failed", f"http_{code}", f"搜索服务返回 HTTP {code}，未完成有效搜索。",
            "请稍后重试；若持续失败，请管理员检查 API 密钥、配额及服务可用性。", scope,
        )
    except httpx.RequestError:
        logger.warning("web_search: provider network failure")
        return _web_error(
            "tool_failed", "network_error", "联网搜索连接失败，未完成搜索。",
            "请检查网络后保留原查询与时间范围重试；当前请使用本地资料并说明限制。", scope,
        )
    except Exception:
        # Never serialize/log exception text: httpx URLs and provider errors can contain API keys.
        logger.warning("web_search: invalid response or unexpected provider failure")
        return _web_error(
            "tool_failed", "invalid_response", "搜索服务响应异常，未获得可用搜索结果。",
            "请稍后重试；若持续失败，请管理员检查提供商响应格式与服务状态。", scope,
        )


# Registry mapping tool names to executor functions
TOOL_EXECUTORS: dict[str, Any] = {
    "search_local_news": search_local_news,
    "get_latest_news": get_latest_news,
    "get_news_sources": get_news_sources,
    "web_search": web_search,
}

