"""Scheduler service for periodic news collection.

Uses APScheduler to schedule collection jobs for each enabled source
based on their configured fetch_interval.

Run with: python -m app.tasks.scheduler
"""

import asyncio
import json
import signal
import sys
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.core.cache import get_redis
from app.core.database import async_session_factory, init_db
from app.core.logging import logger
from app.models.news import News
from app.models.source import Source
from app.services.collection import CollectionService, _collection_lock

from sqlalchemy import select, update, func

from datetime import date


# How often (seconds) to re-scan for new/disabled sources
RESYNC_INTERVAL_SECONDS = 300  # 5 minutes

# ═══════════════════════════════════════════════════════════════
# HARD BUSINESS RULE — DO NOT CHANGE THIS VALUE
# 每日新抓取新闻上限，硬性业务约束，绝对不得超过 5 条。
# ═══════════════════════════════════════════════════════════════
DAILY_HARD_LIMIT = 5


async def _today_news_count() -> int:
    """Return the number of news articles created today (UTC)."""
    async with async_session_factory() as session:
        today_start = datetime.combine(date.today(), datetime.min.time())
        stmt = select(func.count()).select_from(News).where(
            News.created_at >= today_start
        )
        result = await session.execute(stmt)
        return result.scalar() or 0


async def collect_source_job(source_id: int, source_name: str) -> None:
    """APScheduler job: run collection for a single source."""
    async with _collection_lock:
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
            stats = await CollectionService.run_collection(source_id)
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
        except Exception as exc:
            logger.error(
                "Scheduler: unhandled error collecting '{}': {}",
                source_name,
                exc,
            )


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


async def resync_sources(scheduler: AsyncIOScheduler, tracked_ids: set[int]) -> None:
    """Re-scan sources table and add/remove scheduled jobs to match DB state."""
    async with async_session_factory() as session:
        stmt = select(Source).where(Source.enabled == True)
        result = await session.execute(stmt)
        enabled_sources = list(result.scalars().all())

        stmt_disabled = select(Source.id).where(Source.enabled == False)
        result_disabled = await session.execute(stmt_disabled)
        disabled_ids = set(result_disabled.scalars().all())

    current_ids = {s.id for s in enabled_sources}

    # Remove jobs for disabled/deleted sources
    for removed_id in tracked_ids - current_ids:
        job_id = f"collect_{removed_id}"
        job = scheduler.get_job(job_id)
        if job:
            job.remove()
            logger.info("Scheduler: removed job for source id={}", removed_id)
    tracked_ids -= disabled_ids
    tracked_ids -= current_ids - tracked_ids  # clean up

    # Add jobs for new sources
    for source in enabled_sources:
        if source.id not in tracked_ids:
            job_id = f"collect_{source.id}"
            interval_minutes = max(source.fetch_interval or 60, 5)  # minimum 5 min
            scheduler.add_job(
                collect_source_job,
                trigger=IntervalTrigger(minutes=interval_minutes),
                id=job_id,
                args=[source.id, source.name],
                replace_existing=True,
                max_instances=1,
                coalesce=True,
            )
            tracked_ids.add(source.id)
            logger.info(
                "Scheduler: added job for '{}' (id={}) every {} min",
                source.name,
                source.id,
                interval_minutes,
            )


async def run_scheduler():
    """Main scheduler entry point. Sets up APScheduler and runs until stopped."""
    logger.info("Scheduler service starting...")

    # Ensure DB tables exist
    await init_db()

    scheduler = AsyncIOScheduler(
        timezone="UTC",
        job_defaults={
            "coalesce": True,
            "max_instances": 1,
            "misfire_grace_time": 60,
        },
    )

    tracked_ids: set[int] = set()

    # Initial source sync
    await resync_sources(scheduler, tracked_ids)
    logger.info("Scheduler: loaded {} sources", len(tracked_ids))

    # Periodic resync to pick up new/disabled sources
    scheduler.add_job(
        resync_sources,
        trigger=IntervalTrigger(seconds=RESYNC_INTERVAL_SECONDS),
        id="resync_sources",
        args=[scheduler, tracked_ids],
        replace_existing=True,
    )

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
    logger.info("Scheduler started with {} collection jobs. Waiting...", len(tracked_ids))

    await stop_event.wait()

    scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped.")


if __name__ == "__main__":
    try:
        asyncio.run(run_scheduler())
    except KeyboardInterrupt:
        logger.info("Scheduler interrupted.")
        sys.exit(0)
