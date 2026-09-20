"""Collection service — bridges the Pipeline with CrawlTask tracking."""

from datetime import datetime, timezone
import asyncio

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.pipeline import CollectionPipeline, DAILY_NEWS_LIMIT
from app.collectors.rss import RSSCollector
from app.core.database import async_session_factory
from app.core.logging import logger
from app.models.crawl_task import CrawlTask
from app.models.news import News
from app.models.source import Source
from app.services.collection_quota import beijing_day_utc_bounds


# Shared lock to serialize all collection operations (scheduler + manual API)
_collection_lock = asyncio.Lock()


COLLECTOR_MAP = {
    "RSS": RSSCollector,
}


class CollectionService:
    """Orchestrates news collection for a source, managing CrawlTask
    lifecycle and delegating to the CollectionPipeline."""

    @classmethod
    async def run_collection(cls, source_id: int) -> dict:
        """Run the full collection pipeline for a single source.

        Creates a CrawlTask record, executes the pipeline, and updates
        the task and source with results.

        Returns:
            The pipeline stats dict (fetched, new, duplicate, failed, errors).
        """
        async with _collection_lock:
            async with async_session_factory() as session:
                source = await session.get(Source, source_id)
                if source is None:
                    logger.error("Collection failed: source id={} not found", source_id)
                    return {"error": f"Source id={source_id} not found"}

                if not source.enabled:
                    logger.warning("Collection skipped: source id={} is disabled", source_id)
                    return {"error": "Source is disabled"}

                # ── HARD LIMIT CHECK (third layer of defense) ──
                day_start, day_end = beijing_day_utc_bounds()
                count_stmt = select(func.count()).select_from(News).where(
                    News.created_at >= day_start,
                    News.created_at < day_end,
                )
                count_result = await session.execute(count_stmt)
                today_count = count_result.scalar() or 0
                if today_count >= DAILY_NEWS_LIMIT:
                    logger.info(
                        "Collection skipped: daily hard limit reached ({}/{}) in CollectionService",
                        today_count, DAILY_NEWS_LIMIT,
                    )
                    return {"error": f"daily limit reached ({today_count}/{DAILY_NEWS_LIMIT})"}

                collector_cls = COLLECTOR_MAP.get(source.source_type)
                if collector_cls is None:
                    logger.error(
                        "Collection failed: unknown source_type '{}' for source id={}",
                        source.source_type,
                        source_id,
                    )
                    return {"error": f"Unknown source type: {source.source_type}"}

                # Create crawl task record
                crawl_task = CrawlTask(
                    source_id=source.id,
                    task_name=f"collect:{source.name}",
                    status="running",
                    started_at=datetime.now(timezone.utc),
                )
                session.add(crawl_task)
                await session.flush()

                try:
                    collector = collector_cls()
                    pipeline = CollectionPipeline(
                        session=session,
                        source=source,
                        collector=collector,
                    )

                    stats = await pipeline.run()

                    # Update crawl task with results
                    crawl_task.status = "completed"
                    crawl_task.finished_at = datetime.now(timezone.utc)
                    crawl_task.total_fetched = stats.get("fetched", 0)
                    crawl_task.total_new = stats.get("new", 0)
                    crawl_task.total_duplicate = stats.get("duplicate", 0)
                    crawl_task.total_failed = stats.get("failed", 0)
                    if stats.get("errors"):
                        crawl_task.error_message = "; ".join(stats["errors"][:5])

                    # Update source last_fetched_at
                    source.last_fetched_at = datetime.now(timezone.utc)

                    await session.commit()

                    logger.info(
                        "Collection completed for source '{}': fetched={}, new={}",
                        source.name,
                        stats.get("fetched", 0),
                        stats.get("new", 0),
                    )
                    return stats

                except asyncio.CancelledError:
                    # asyncio.wait_for() cancels a stuck collection. Persist
                    # the terminal state before propagating cancellation so
                    # crawl_tasks cannot remain "running" forever.
                    crawl_task.status = "failed"
                    crawl_task.finished_at = datetime.now(timezone.utc)
                    crawl_task.error_message = "Collection cancelled or timed out"
                    await session.commit()
                    logger.error(
                        "Collection cancelled for source '{}'",
                        source.name,
                    )
                    raise
                except Exception as exc:
                    crawl_task.status = "failed"
                    crawl_task.finished_at = datetime.now(timezone.utc)
                    crawl_task.error_message = str(exc)[:500]
                    await session.commit()

                    logger.error(
                        "Collection failed for source '{}': {}",
                        source.name,
                        exc,
                    )
                    return {"error": str(exc)}

    @classmethod
    async def get_enabled_sources(cls, session: AsyncSession) -> list[Source]:
        """Get all enabled sources."""
        stmt = select(Source).where(Source.enabled == True)
        result = await session.execute(stmt)
        return list(result.scalars().all())

