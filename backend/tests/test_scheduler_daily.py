"""Daily Beijing-time scheduler regressions."""

import asyncio
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.tasks import scheduler


class DailyCollectionScheduleTests(unittest.TestCase):
    def test_next_run_is_beijing_0400(self):
        trigger = scheduler.daily_collection_trigger()
        now = datetime(2026, 9, 12, 16, 10, tzinfo=timezone.utc)
        next_run = trigger.get_next_fire_time(None, now)

        self.assertEqual(next_run.astimezone(timezone.utc),
                         datetime(2026, 9, 12, 20, 0, tzinfo=timezone.utc))
        self.assertEqual(next_run.hour, 4)
        self.assertEqual(next_run.utcoffset().total_seconds(), 8 * 60 * 60)


class DailyCollectionBatchTests(unittest.IsolatedAsyncioTestCase):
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

