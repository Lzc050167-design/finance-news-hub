"""Integration quota checks with real query builders and in-memory SQLite only."""
import sqlite3
import unittest
from contextlib import ExitStack
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from sqlalchemy.dialects import sqlite
from app.collectors import pipeline
from app.collectors.base import NormalizedNewsItem
from app.services import collection
from app.tasks import scheduler

START, END = datetime(2026, 9, 11, 16), datetime(2026, 9, 12, 16)


class MemorySession:
    def __init__(self, rows):
        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE news (created_at TEXT, source_id INTEGER, category_id INTEGER)")
        self.db.executemany("INSERT INTO news VALUES (?, ?, ?)", rows)
        self.queries = []
        self.results = []
        self.add = MagicMock()
        self.commit = AsyncMock()
        self.rollback = AsyncMock()
        self.get = AsyncMock(return_value=SimpleNamespace(id=1, enabled=True, source_type="RSS", name="fixture"))

    async def execute(self, stmt):
        sql = str(stmt.compile(dialect=sqlite.dialect(), compile_kwargs={"literal_binds": True}))
        self.queries.append(sql)
        rows = self.db.execute(sql).fetchall()
        self.results.append(rows)
        return SimpleNamespace(scalar=lambda: rows[0][0], all=lambda: rows)

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class QuotaIntegrationTests(unittest.IsolatedAsyncioTestCase):
    def session(self, rows):
        session = MemorySession(rows)
        self.addCleanup(session.db.close)
        return session

    async def test_scheduler_includes_early_morning_excludes_next_midnight(self):
        db = self.session([
            ("2026-09-11 15:59:59.999999", 1, 1),
            ("2026-09-11 16:00:00.000000", 1, 1),
            ("2026-09-11 19:00:00.000000", 1, 1),
            ("2026-09-12 15:59:59.999999", 2, 2),
            ("2026-09-12 16:00:00.000000", 1, 1),
        ])
        with patch.object(scheduler, "async_session_factory", return_value=db), patch.object(scheduler, "beijing_day_utc_bounds", return_value=(START, END)):
            self.assertEqual(await scheduler._today_news_count(), 3)

    async def test_service_stops_at_twenty_including_before_eight_am(self):
        db = self.session([("2026-09-11 17:00:00.000000", 1, 1)] * 20)
        with patch.object(collection, "async_session_factory", return_value=db), patch.object(collection, "beijing_day_utc_bounds", return_value=(START, END)):
            result = await collection.CollectionService.run_collection(1)
        self.assertIn("20/20", result["error"])
        db.add.assert_not_called()
        db.commit.assert_not_awaited()

    async def test_pipeline_total_source_category_share_one_window(self):
        db = self.session([
            ("2026-09-11 17:00:00.000000", 1, 1),
            ("2026-09-11 18:00:00.000000", 2, 1),
            ("2026-09-12 16:00:00.000000", 1, 1),
        ])
        collector = SimpleNamespace(fetch=AsyncMock(return_value=[]))
        with patch.object(pipeline, "beijing_day_utc_bounds", return_value=(START, END)):
            await pipeline.CollectionPipeline(db, SimpleNamespace(id=1, name="fixture"), collector).run()
        self.assertEqual(db.results, [[(2,)], [(1,)], [(1, 2)]])
        for sql in db.queries:
            self.assertNotIn("CURRENT_DATE", sql.upper())

    async def check_insert_clock(self, clock, expected_inserts):
        db = self.session([])
        item = NormalizedNewsItem(title="Fixture title", content="<p>fixture</p>", original_url="https://example.test/story", image_url="https://example.test/img", published_at=None)
        collector = SimpleNamespace(fetch=AsyncMock(return_value=[object()]), parse=AsyncMock(return_value=item))
        run = pipeline.CollectionPipeline(db, SimpleNamespace(id=1, name="fixture"), collector)
        record = SimpleNamespace()
        with ExitStack() as stack:
            stack.enter_context(patch.object(pipeline, "beijing_day_utc_bounds", return_value=(START, END)))
            stack.enter_context(patch.object(pipeline, "fetch_article_content", return_value=""))
            frozen = stack.enter_context(patch.object(pipeline, "datetime"))
            frozen.now.return_value = clock
            stack.enter_context(patch.object(pipeline.NewsDeduplicator, "is_duplicate", AsyncMock(return_value=(False, ""))))
            stack.enter_context(patch.object(run, "_resolve_category_id", AsyncMock(return_value=1)))
            stack.enter_context(patch.object(run, "_build_news", return_value=record))
            stack.enter_context(patch.object(pipeline, "translate_title", AsyncMock(return_value="Fixture title"), create=True))
            stack.enter_context(patch.object(pipeline, "generate_chinese_headline", AsyncMock(return_value="Fixture title"), create=True))
            stack.enter_context(patch.object(pipeline, "optimize_structured_title", return_value=None, create=True))
            result = await run.run()
        self.assertEqual(result["new"], expected_inserts)
        self.assertEqual(db.add.call_count, expected_inserts)
        if expected_inserts:
            self.assertEqual(record.created_at, clock.replace(tzinfo=None))

    async def test_llm_crossing_midnight_cannot_use_yesterdays_quota(self):
        await self.check_insert_clock(END.replace(tzinfo=timezone.utc), 0)

    async def test_normal_insert_pins_utc_timestamp_to_counted_day(self):
        await self.check_insert_clock(datetime(2026, 9, 11, 17, tzinfo=timezone.utc), 1)


if __name__ == "__main__":
    unittest.main()

