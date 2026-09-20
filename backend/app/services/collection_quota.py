"""Beijing calendar-day boundaries for UTC-stored collection timestamps."""

from datetime import datetime, timedelta, timezone

# Collection quotas use present-day Beijing time (UTC+08:00, no DST).
BEIJING_TIMEZONE = timezone(timedelta(hours=8))


def beijing_day_utc_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return [start, end) as naive UTC values for MySQL DATETIME comparisons.

    News.created_at is written in UTC, but MySQL's CURRENT_DATE() follows its
    session timezone. Explicit bounds keep all quota checks independent of it.
    An injected clock must be timezone-aware to avoid assuming the host timezone.
    """
    if now is None:
        now = datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    midnight = now.astimezone(BEIJING_TIMEZONE).replace(
        hour=0, minute=0, second=0, microsecond=0,
    )
    start = midnight.astimezone(timezone.utc).replace(tzinfo=None)
    return start, start + timedelta(days=1)

