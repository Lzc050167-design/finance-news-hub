"""Scheduler service for periodic news collection.

Uses APScheduler to start one sequential collection batch every day at
04:00 Beijing time.

Run with: python -m app.tasks.scheduler
"""

import asyncio
import json
import signal
import sys
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from app.core.cache import get_redis
from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.models.crawl_task import CrawlTask
from app.models.news import News
from app.models.source import Source
from app.services.collection import CollectionService
from app.services.collection_quota import BEIJING_TIMEZONE, beijing_day_utc_bounds

from sqlalchemy import select, update, func

# ═══════════════════════════════════════════════════════════════
# 每日新抓取新闻上限（与 pipeline.py 的 DAILY_NEWS_LIMIT 保持一致）
DAILY_HARD_LIMIT = 20
# A stuck RSS/content/LLM request must not keep the scheduler blocked forever.
COLLECTION_TIMEOUT_SECONDS = 10 * 60
STALE_TASK_MINUTES = 15
# ═══════════════════════════════════════════════════════════════


async def _today_news_count() -> int:
    """Count UTC-stored articles in the current Beijing calendar day."""
    async with async_session_factory() as session:
        day_start, day_end = beijing_day_utc_bounds()
        stmt = select(func.count()).select_from(News).where(
            News.created_at >= day_start,
            News.created_at < day_end,
        )
        result = await session.execute(stmt)
        return result.scalar() or 0


async def mark_stale_crawl_tasks() -> None:
    """Close crawl tasks left running by an interrupted scheduler process."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=STALE_TASK_MINUTES)
    async with async_session_factory() as session:
        stmt = (
            update(CrawlTask)
            .where(
                CrawlTask.status == "running",
                CrawlTask.started_at < cutoff,
            )
            .values(
                status="failed",
                finished_at=datetime.now(timezone.utc),
                error_message="Marked failed after scheduler interruption",
            )
        )
        result = await session.execute(stmt)
        await session.commit()
        if result.rowcount:
            logger.warning("Scheduler: marked {} stale crawl tasks as failed", result.rowcount)


async def collect_source_job(source_id: int, source_name: str) -> None:
    """APScheduler job: run collection for a single source."""
    # ── HARD LIMIT CHECK (second layer of defense) ──
    today_count = await _today_news_count()
    if today_count >= DAILY_HARD_LIMIT:
        logger.info(
            "Scheduler: daily hard limit reached ({}/{}), skipping '{}'",
            today_count, DAILY_HARD_LIMIT, source_name,
        )
        return

    logger.info("Scheduler: starting collection for '{}' (id={})", source_name, source_id)
    try:
        # CollectionService owns the shared collection lock. Acquiring it here
        # as well caused a non-reentrant asyncio.Lock deadlock.
        stats = await asyncio.wait_for(
            CollectionService.run_collection(source_id),
            timeout=COLLECTION_TIMEOUT_SECONDS,
        )
        if "error" in stats:
            logger.warning(
                "Scheduler: collection for '{}' returned error: {}",
                source_name,
                stats["error"],
            )
        else:
            logger.info(
                "Scheduler: collection for '{}' done — fetched={}, new={}",
                source_name,
                stats.get("fetched", 0),
                stats.get("new", 0),
            )
        # Notify WebSocket clients if there are new articles
        new_count = stats.get("new", 0)
        if new_count > 0:
            try:
                r = await get_redis()
                if r is not None:
                    await r.publish("news:new", json.dumps({
                        "source_id": source_id,
                        "source_name": source_name,
                        "new_count": new_count,
                        "fetched": stats.get("fetched", 0),
                    }))
                    logger.debug("Scheduler: published news:new for '{}' ({} new)", source_name, new_count)
            except Exception as exc:
                logger.debug("Scheduler: Redis publish failed (non-fatal): {}", exc)
    except asyncio.TimeoutError:
        logger.error(
            "Scheduler: collection for '{}' timed out after {} seconds",
            source_name,
            COLLECTION_TIMEOUT_SECONDS,
        )
    except Exception as exc:
        logger.error(
            "Scheduler: unhandled error collecting '{}': {}",
            source_name,
            exc,
        )


async def _get_enabled_sources() -> list[Source]:
    """Load sources when the daily batch starts, prioritising least-recently fetched."""
    async with async_session_factory() as session:
        stmt = (
            select(Source)
            .where(Source.enabled == True)
            .order_by(Source.last_fetched_at.asc(), Source.id.asc())
        )
        result = await session.execute(stmt)
        return list(result.scalars().all())


async def collect_all_sources_job() -> None:
    """Run enabled sources sequentially from 04:00 Beijing time.

    One coordinator avoids starting every source simultaneously. The daily
    and per-source/category limits remain enforced by the existing layers.
    """
    sources = await _get_enabled_sources()
    logger.info(
        "Scheduler: Beijing 04:00 collection batch starting with {} sources",
        len(sources),
    )

    processed = 0
    for source in sources:
        if await _today_news_count() >= DAILY_HARD_LIMIT:
            logger.info(
                "Scheduler: Beijing daily limit reached; ending batch after {} sources",
                processed,
            )
            break
        await collect_source_job(source.id, source.name)
        processed += 1

    logger.info(
        "Scheduler: Beijing 04:00 collection batch finished; processed={}/{}",
        processed,
        len(sources),
    )


def daily_collection_trigger() -> CronTrigger:
    """Build the explicit Beijing-time schedule for the collection batch."""
    return CronTrigger(hour=4, minute=0, timezone=BEIJING_TIMEZONE)


NEWS_EXPIRY_DAYS = 90


async def archive_old_news_job() -> None:
    """Daily job: archive published news older than NEWS_EXPIRY_DAYS."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=NEWS_EXPIRY_DAYS)
    logger.info("Cleanup: archiving published news older than {}", cutoff.isoformat())
    try:
        async with async_session_factory() as session:
            stmt = (
                update(News)
                .where(
                    News.status == "published",
                    News.published_at < cutoff,
                )
                .values(status="archived")
            )
            result = await session.execute(stmt)
            await session.commit()
            archived = result.rowcount
            logger.info("Cleanup: archived {} old news articles", archived)
    except Exception as exc:
        logger.error("Cleanup: error archiving old news: {}", exc)


async def run_scheduler():
    """Main scheduler entry point. Sets up APScheduler and runs until stopped."""
    logger.info("Scheduler service starting...")

    # Ensure DB tables exist
    await init_db()
    await mark_stale_crawl_tasks()

    scheduler = AsyncIOScheduler(
        timezone="UTC",
        job_defaults={
            "coalesce": True,
            "max_instances": 1,
            "misfire_grace_time": 60,
        },
    )

    # Daily collection: one sequential batch at 04:00 Beijing time.
    scheduler.add_job(
        collect_all_sources_job,
        trigger=daily_collection_trigger(),
        id="collect_all_sources_beijing_0400",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=60 * 60,
    )
    logger.info("Scheduler: added daily collection batch at 04:00 Asia/Shanghai")

    # Daily cleanup: archive news older than 90 days
    scheduler.add_job(
        archive_old_news_job,
        trigger=CronTrigger(hour=4, minute=0),
        id="archive_old_news",
        replace_existing=True,
    )
    logger.info("Scheduler: added daily news cleanup job at 04:00 UTC")

    # Graceful shutdown
    stop_event = asyncio.Event()

    def handle_signal(sig, frame):
        logger.info(f"Scheduler received signal {sig}, shutting down...")
        stop_event.set()

    signal.signal(signal.SIGINT, handle_signal)
    signal.signal(signal.SIGTERM, handle_signal)

    scheduler.start()
    logger.info("Scheduler started. Waiting for daily Beijing 04:00 collection batch...")

    await stop_event.wait()

    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(run_scheduler())
    except KeyboardInterrupt:
        logger.info("Scheduler interrupted.")
        sys.exit(0)

