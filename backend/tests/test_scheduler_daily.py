"""Daily Beijing-time scheduler regressions."""

import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.scripts.source_config import RSS_SOURCES
from app.services.collection import CollectionService
from app.tasks import scheduler


class DailyCollectionScheduleTests(unittest.TestCase):
    def test_removed_sources_are_not_seeded(self):
        removed = {
            "新浪财经-国内": "/sina/finance/china",
            "36氪": "36kr.com/feed",
            "IT之家": "ithome.com/rss",
            "机器之心": "jiqizhixin.com/rss",
            "澎湃新闻-科技": "thepaper.cn/rss_newsDetail",
        }
        names = {source["name"] for source in RSS_SOURCES}
        feed_urls = "\n".join(source["feed_url"] for source in RSS_SOURCES)
        for name, feed_fragment in removed.items():
            self.assertNotIn(name, names)
            self.assertNotIn(feed_fragment, feed_urls)

    def test_next_run_is_beijing_0400(self):
        trigger = scheduler.daily_collection_trigger()
        now = datetime(2026, 9, 12, 16, 10, tzinfo=timezone.utc)
        next_run = trigger.get_next_fire_time(None, now)

        self.assertEqual(next_run.astimezone(timezone.utc),
                         datetime(2026, 9, 12, 20, 0, tzinfo=timezone.utc))
        self.assertEqual(next_run.hour, 4)
        self.assertEqual(next_run.utcoffset().total_seconds(), 8 * 60 * 60)


class DailyCollectionBatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_deleted_source_does_not_start_collection(self):
        session = AsyncMock()
        session.get.return_value = None
        with (
            patch("app.services.collection.async_session_factory") as session_factory,
            patch("app.services.collection.CollectionPipeline") as pipeline,
        ):
            session_factory.return_value.__aenter__.return_value = session
            result = await CollectionService.run_collection(16)

        self.assertEqual(result, {"error": "Source id=16 not found"})
        session.get.assert_awaited_once_with(scheduler.Source, 16)
        session.execute.assert_not_awaited()
        pipeline.assert_not_called()

    async def test_batch_stops_before_next_source_when_limit_is_reached(self):
        sources = [SimpleNamespace(id=i, name=f"source-{i}") for i in range(1, 4)]
        with (
            patch.object(scheduler, "_get_enabled_sources", AsyncMock(return_value=sources)),
            patch.object(scheduler, "_today_news_count", AsyncMock(side_effect=[0, 0, 20])),
            patch.object(scheduler, "collect_source_job", AsyncMock()) as collect,
        ):
            await scheduler.collect_all_sources_job()

        self.assertEqual([call.args for call in collect.await_args_list],
                         [(1, "source-1"), (2, "source-2")])

    async def test_sources_are_processed_sequentially(self):
        sources = [SimpleNamespace(id=i, name=f"source-{i}") for i in range(1, 4)]
        active = 0
        maximum_active = 0
        order = []

        async def collect(source_id, _source_name):
            nonlocal active, maximum_active
            active += 1
            maximum_active = max(maximum_active, active)
            order.append(source_id)
            await asyncio.sleep(0)
            active -= 1

        with (
            patch.object(scheduler, "_get_enabled_sources", AsyncMock(return_value=sources)),
            patch.object(scheduler, "_today_news_count", AsyncMock(return_value=0)),
            patch.object(scheduler, "collect_source_job", side_effect=collect),
        ):
            await scheduler.collect_all_sources_job()

        self.assertEqual(order, [1, 2, 3])
        self.assertEqual(maximum_active, 1)


if __name__ == "__main__":
    unittest.main()

