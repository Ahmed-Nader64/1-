"""Timezone utilities using Python's standard library zoneinfo."""

from __future__ import annotations

from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def is_valid_timezone(tz_name: str) -> bool:
    """Return True if tz_name is a recognized IANA timezone identifier."""
    if not tz_name or not isinstance(tz_name, str):
        return False
    try:
        ZoneInfo(tz_name.strip())
        return True
    except ZoneInfoNotFoundError:
        return False


def get_zoneinfo(tz_name: str | None) -> ZoneInfo:
    """Resolve an IANA timezone name to ZoneInfo, defaulting safely to UTC."""
    if tz_name:
        try:
            return ZoneInfo(tz_name.strip())
        except ZoneInfoNotFoundError:
            pass
    return ZoneInfo("UTC")


def local_now(tz_name: str | None, *, now_utc: datetime | None = None) -> datetime:
    """Return an aware datetime in the specified IANA timezone."""
    base = now_utc or datetime.now(timezone.utc)
    if base.tzinfo is None:
        base = base.replace(tzinfo=timezone.utc)
    return base.astimezone(get_zoneinfo(tz_name))


def local_today(tz_name: str | None, *, now_utc: datetime | None = None) -> date:
    """Return the calendar date in the user's local timezone."""
    return local_now(tz_name, now_utc=now_utc).date()


def to_local_datetime(dt: datetime | None, tz_name: str | None) -> datetime | None:
    """Convert a stored UTC (or naive UTC) datetime into the user's local timezone."""
    if dt is None:
        return None
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(get_zoneinfo(tz_name))
