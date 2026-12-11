"""Centralized text, date, integer, and UTC datetime normalization utilities."""

from __future__ import annotations

from datetime import date, datetime, timezone


def clean_text(value: str | None) -> str | None:
    """Trim surrounding whitespace and normalize blank strings to None."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def parse_iso_date(raw: str | None) -> date | None:
    """Parse a YYYY-MM-DD string or return None on blank or invalid input."""
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip())
    except ValueError:
        return None


def parse_positive_int(raw: str | int | None) -> int | None:
    """Parse a strictly positive integer from query or form input, returning None otherwise."""
    if raw in (None, "", 0, "0"):
        return None
    try:
        parsed = int(raw)
        return parsed if parsed > 0 else None
    except (TypeError, ValueError):
        return None


def ensure_utc(dt: datetime) -> datetime:
    """Ensure a datetime object is timezone-aware in UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)
