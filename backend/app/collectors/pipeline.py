import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import BaseCollector, NormalizedNewsItem
from app.collectors.classifier import NewsClassifier
from app.collectors.cleaner import NewsCleaner
from app.collectors.content_fetcher import fetch_article_content
from app.collectors.deduplicator import NewsDeduplicator
from app.core.logging import logger
from app.models.category import Category
from app.models.news import News
from app.services.collection_quota import beijing_day_utc_bounds

from app.services.translator import generate_chinese_headline, optimize_structured_title

# ═══════════════════════════════════════════════════════════════
# 每日新抓取新闻上限
DAILY_NEWS_LIMIT = 20
# Prevent the first source in the schedule from consuming the whole daily quota.
SOURCE_DAILY_LIMIT = 2
# 单个分类每日最多收录条数，确保各类别均衡覆盖
CATEGORY_CAP = 4
# Old feed entries should not consume today's limited collection quota.
MAX_ARTICLE_AGE_DAYS = 7
# ═══════════════════════════════════════════════════════════════


class CollectionPipeline:
    """Orchestrates the full news collection pipeline: fetch, clean,
    classify, deduplicate, and persist."""

    def __init__(
        self,
        session: AsyncSession,
        source,
        collector: BaseCollector,
    ) -> None:
        self._session = session
        self._source = source
        self._collector = collector

    async def run(self) -> dict:
        """Execute the full collection pipeline for the configured source.

        Returns:
            A statistics dictionary with keys ``fetched``, ``new``,
            ``duplicate``, ``failed``, and ``errors``.
        """
        stats: dict = {
            "fetched": 0,
            "new": 0,
            "duplicate": 0,
            "failed": 0,
            "skipped_stale": 0,
            "errors": [],
        }

        logger.info("Starting collection pipeline for source: {}", self._source.name)

        try:
            raw_items = await self._collector.fetch(self._source)
        except Exception as exc:
            logger.error("Fatal error fetching source {}: {}", self._source.name, exc)
            stats["errors"].append(f"fetch error: {exc}")
            return stats

        stats["fetched"] = len(raw_items)
        deduplicator = NewsDeduplicator(self._session)

        # All quota dimensions share the same Beijing day, stored as UTC.
        day_start, day_end = beijing_day_utc_bounds()
        count_stmt = select(func.count()).select_from(News).where(
            News.created_at >= day_start,
            News.created_at < day_end,
        )
        count_result = await self._session.execute(count_stmt)
        today_count = count_result.scalar() or 0
        if today_count >= DAILY_NEWS_LIMIT:
            logger.info(
                "Daily limit reached ({}/{}). Skipping collection for '{}'.",
                today_count, DAILY_NEWS_LIMIT, self._source.name,
            )
            stats["errors"].append(f"daily limit reached ({today_count}/{DAILY_NEWS_LIMIT})")
            return stats
        logger.info("Today's collection so far: {}/{}", today_count, DAILY_NEWS_LIMIT)

        source_count_stmt = select(func.count()).select_from(News).where(
            News.created_at >= day_start,
            News.created_at < day_end,
            News.source_id == self._source.id,
        )
        source_count_result = await self._session.execute(source_count_stmt)
        source_today_count = source_count_result.scalar() or 0
        if source_today_count >= SOURCE_DAILY_LIMIT:
            logger.info(
                "Source daily limit reached ({}/{}). Skipping '{}'.",
                source_today_count, SOURCE_DAILY_LIMIT, self._source.name,
            )
            return stats

        # Query per-category counts for today to enforce category balance
        cat_count_stmt = (
            select(News.category_id, func.count())
            .where(News.created_at >= day_start, News.created_at < day_end)
            .group_by(News.category_id)
        )
        cat_count_result = await self._session.execute(cat_count_stmt)
        category_counts: dict[int | None, int] = {
            row[0]: row[1] for row in cat_count_result.all()
        }

        category_cache: dict[str, int | None] = {}

        for raw_item in raw_items:
            try:
                normalized = await self._collector.parse(raw_item)
            except Exception as exc:
                logger.warning("Parse failed for item: {}", exc)
                stats["failed"] += 1
                stats["errors"].append(f"parse error: {exc}")
                continue

            # Save raw summary HTML before cleaning strips it — used as
            # fallback content when the original-URL fetch fails.
            raw_summary_html = normalized.summary or ""

            try:
                normalized = self._clean_item(normalized)
            except Exception as exc:
                logger.warning("Cleaning failed for item '{}': {}", normalized.title, exc)
                stats["failed"] += 1
                stats["errors"].append(f"clean error: {exc}")
                continue

            if not NewsCleaner.validate_item(normalized):
                logger.debug("Item failed validation, skipping: {}", normalized.title)
                stats["failed"] += 1
                stats["errors"].append(f"validation failed: {normalized.title}")
                continue

            if normalized.published_at:
                published_at = normalized.published_at
                if published_at.tzinfo is None:
                    published_at = published_at.replace(tzinfo=timezone.utc)
                now_utc = datetime.now(timezone.utc)
                if (
                    published_at < now_utc - timedelta(days=MAX_ARTICLE_AGE_DAYS)
                    or published_at > now_utc + timedelta(days=1)
                ):
                    stats["skipped_stale"] += 1
                    logger.debug(
                        "Skipping stale/future item '{}' (published_at={})",
                        normalized.title, published_at,
                    )
                    continue

            # --- Fetch full article content if RSS only provided a summary ---
            if not normalized.content and normalized.original_url:
                try:
                    fetched = await asyncio.to_thread(
                        fetch_article_content, normalized.original_url
                    )
                    if fetched:
                        normalized.content = fetched
                        logger.debug("Fetched article content for: {}", normalized.title)
                except Exception as exc:
                    logger.debug("Content fetch failed for '{}': {}", normalized.title, exc)

            # --- Fallback: use the raw RSS summary/description HTML as content ---
            if not normalized.content and raw_summary_html:
                sanitized = NewsCleaner.sanitize_content(raw_summary_html)
                if sanitized and len(sanitized) > 50:
                    normalized.content = sanitized
                    logger.debug(
                        "Using RSS summary HTML as content for: {}",
                        normalized.title,
                    )

            normalized.content_hash = NewsCleaner.compute_content_hash(
                title=normalized.title,
                source_name=self._source.name,
                published_date=normalized.published_at,
            )

            normalized.category_slug = NewsClassifier.classify(
                title=normalized.title,
                summary=normalized.summary,
            )

            is_dup, reason = await deduplicator.is_duplicate(normalized)
            if is_dup:
                logger.debug("Skipping duplicate item: {} ({})", normalized.title, reason)
                stats["duplicate"] += 1
                continue

            # Check daily limit before saving
            if beijing_day_utc_bounds() != (day_start, day_end):
                logger.info("Beijing day changed; defer remaining items to the next collection run")
                break
            if today_count + stats["new"] >= DAILY_NEWS_LIMIT:
                logger.info(
                    "Daily limit reached ({}/{}). Stopping collection for '{}'.",
                    today_count + stats["new"], DAILY_NEWS_LIMIT, self._source.name,
                )
                break

            if source_today_count + stats["new"] >= SOURCE_DAILY_LIMIT:
                logger.info(
                    "Source daily limit reached ({}/{}). Stopping '{}'.",
                    source_today_count + stats["new"], SOURCE_DAILY_LIMIT, self._source.name,
                )
                break

            try:
                # --- Generate Chinese headline ---
                original_title = normalized.title

                # First try structured title optimization (SEC filings, etc.)
                optimized = optimize_structured_title(original_title)
                if optimized:
                    normalized.title = optimized
                    logger.debug("Structured title optimized: {} -> {}", original_title[:60], normalized.title)
                else:
                    # Fall back to LLM-based headline generation
                    normalized.title = await generate_chinese_headline(
                        original_title, normalized.content or ""
                    )
                    if normalized.title != original_title:
                        logger.debug("Headline: {} -> {}", original_title[:60], normalized.title)

                category_id = await self._resolve_category_id(
                    normalized.category_slug, category_cache
                )

                # Check per-category cap to ensure balanced coverage
                cat_count = category_counts.get(category_id, 0)
                if cat_count >= CATEGORY_CAP:
                    logger.debug(
                        "Category cap reached for '{}' ({}/{}), skipping: {}",
                        normalized.category_slug, cat_count, CATEGORY_CAP, normalized.title,
                    )
                    stats["duplicate"] += 1  # count as skipped
                    continue

                # LLM/content work may cross midnight. Never apply yesterday's
                # counters to a new-day insert; the next run reloads all quotas.
                created_at = datetime.now(timezone.utc).replace(tzinfo=None)
                if not day_start <= created_at < day_end:
                    logger.info("Beijing day changed before insert; defer remaining items")
                    break
                news_record = self._build_news(normalized, category_id)
                news_record.created_at = created_at
                self._session.add(news_record)
                # Commit each record individually so a single failure
                # (e.g. duplicate URL) doesn't roll back the entire batch.
                await self._session.commit()
                stats["new"] += 1
                category_counts[category_id] = cat_count + 1
                logger.debug("Added new item: {}", normalized.title)
            except Exception as exc:
                await self._session.rollback()
                logger.warning("Failed to create News record for '{}': {}", normalized.title, exc)
                stats["failed"] += 1
                stats["errors"].append(f"db error: {exc}")
                continue

        logger.info(
            "Pipeline complete for source '{}': fetched={}, new={}, duplicate={}, failed={}",
            self._source.name,
            stats["fetched"],
            stats["new"],
            stats["duplicate"],
            stats["failed"],
        )

        return stats

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _clean_item(item: NormalizedNewsItem) -> NormalizedNewsItem:
        """Apply all cleaning steps to a normalized item in-place."""
        item.title = NewsCleaner.normalize_title(item.title)
        if item.summary:
            item.summary = NewsCleaner.clean_html(item.summary)
            item.summary = NewsCleaner.clean_whitespace(item.summary)
            item.summary = NewsCleaner.truncate_summary(item.summary)
        if item.content:
            item.content = NewsCleaner.sanitize_content(item.content)
        if item.original_url:
            item.original_url = NewsCleaner.normalize_url(item.original_url)
        if item.image_url:
            item.image_url = NewsCleaner.normalize_url(item.image_url)
        if item.author:
            item.author = NewsCleaner.clean_whitespace(item.author)
        return item

    async def _resolve_category_id(
        self,
        slug: str | None,
        cache: dict[str, int | None],
    ) -> int | None:
        """Look up the category ID for *slug*, using an in-memory cache."""
        if slug is None:
            return None
        if slug in cache:
            return cache[slug]

        stmt = select(Category.id).where(Category.slug == slug).limit(1)
        result = await self._session.execute(stmt)
        category_id = result.scalar_one_or_none()
        cache[slug] = category_id
        return category_id

    def _build_news(self, item: NormalizedNewsItem, category_id: int | None) -> News:
        """Construct a News ORM instance from a normalized item."""
        return News(
            source_id=self._source.id,
            category_id=category_id,
            external_id=item.external_id,
            title=item.title,
            summary=item.summary,
            content=item.content,
            original_url=item.original_url,
            image_url=item.image_url,
            author=item.author,
            published_at=item.published_at or datetime.now(timezone.utc),
            language=item.language,
            content_hash=item.content_hash,
            status="published",
        )

