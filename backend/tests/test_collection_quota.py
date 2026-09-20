"""Standalone quota regressions: python -m unittest discover -s tests -p test_collection_quota.py."""

import sqlite3
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app.services.collection_quota import beijing_day_utc_bounds


class BeijingQuotaTests(unittest.TestCase):
    def test_midnight_and_eight_am_share_the_same_day(self):
        for clock in (
            "2026-09-11T16:00:00+00:00",  # Beijing midnight
            "2026-09-11T23:59:59+00:00",  # Before Beijing 08:00
            "2026-09-12T00:00:00+00:00",  # Beijing 08:00
            "2026-09-12T15:59:59+00:00",  # End of Beijing day
        ):
            with self.subTest(clock=clock):
                self.assertEqual(
                    beijing_day_utc_bounds(datetime.fromisoformat(clock)),
                    (datetime(2026, 9, 11, 16), datetime(2026, 9, 12, 16)),
                )

    def test_exact_midnight_moves_window(self):
        before = datetime(2026, 9, 12, 15, 59, 59, 999999, tzinfo=timezone.utc)
        after = before + timedelta(microseconds=1)
        self.assertEqual(beijing_day_utc_bounds(before)[1], beijing_day_utc_bounds(after)[0])

    def test_month_year_and_leap_boundaries(self):
        for clock, start in (
            ("2027-01-01T00:00:00+08:00", datetime(2026, 12, 31, 16)),
            ("2026-10-01T00:00:00+08:00", datetime(2026, 9, 30, 16)),
            ("2028-02-29T12:00:00+08:00", datetime(2028, 2, 28, 16)),
        ):
            with self.subTest(clock=clock):
                self.assertEqual(beijing_day_utc_bounds(datetime.fromisoformat(clock)),
                                 (start, start + timedelta(days=1)))

    def test_input_timezone_does_not_change_window(self):
        self.assertEqual(
            beijing_day_utc_bounds(datetime.fromisoformat("2026-09-12T03:00:00+08:00")),
            beijing_day_utc_bounds(datetime.fromisoformat("2026-09-11T12:00:00-07:00")),
        )

    def test_naive_clock_is_rejected(self):
        with self.assertRaises(ValueError):
            beijing_day_utc_bounds(datetime(2026, 9, 12))

    def test_default_clock_is_explicitly_utc(self):
        clock = datetime(2026, 9, 11, 17, tzinfo=timezone.utc)
        with patch("app.services.collection_quota.datetime") as mocked:
            mocked.now.return_value = clock
            bounds = beijing_day_utc_bounds()
            mocked.now.assert_called_once_with(timezone.utc)
        self.assertEqual(bounds, (datetime(2026, 9, 11, 16), datetime(2026, 9, 12, 16)))
        self.assertIsNone(bounds[0].tzinfo)
        self.assertIsNone(bounds[1].tzinfo)

    def test_sql_half_open_window_includes_early_morning_only_once(self):
        start, end = beijing_day_utc_bounds(datetime.fromisoformat("2026-09-12T01:00:00+08:00"))
        with sqlite3.connect(":memory:") as db:
            db.execute("CREATE TABLE news (created_at TEXT, source_id INTEGER, category_id INTEGER)")
            db.executemany("INSERT INTO news VALUES (?, ?, ?)", [
                ("2026-09-11 15:59:59", 1, 1),
                ("2026-09-11 16:00:00", 1, 1),
                ("2026-09-11 19:00:00", 1, 1),
                ("2026-09-12 15:59:59", 2, 2),
                ("2026-09-12 16:00:00", 1, 1),
            ])
            params = (str(start), str(end))
            where = "created_at >= ? AND created_at < ?"
            self.assertEqual(db.execute(f"SELECT COUNT(*) FROM news WHERE {where}", params).fetchone()[0], 3)
            self.assertEqual(db.execute(f"SELECT COUNT(*) FROM news WHERE {where} AND source_id=1", params).fetchone()[0], 2)
            self.assertEqual(db.execute(f"SELECT category_id, COUNT(*) FROM news WHERE {where} GROUP BY category_id", params).fetchall(), [(1, 2), (2, 1)])


if __name__ == "__main__":
    unittest.main()

