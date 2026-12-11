"""Multi-worker database-backed sliding-window rate limiter for authentication routes."""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, func, select

from app.extensions import db
from app.models.base import utc_now
from app.models.rate_limit import AuthRateLimitAttempt


def _cutoff(window_seconds: int):
    return utc_now() - timedelta(seconds=max(1, int(window_seconds)))


def is_rate_limited(key: str, *, max_attempts: int, window_seconds: int) -> bool:
    """Return True if key has reached or exceeded max_attempts inside window_seconds."""
    cutoff = _cutoff(window_seconds)
    # Opportunistic cleanup of expired rows for this scope keeps queries fast
    db.session.execute(
        delete(AuthRateLimitAttempt).where(
            AuthRateLimitAttempt.scope_key == key,
            AuthRateLimitAttempt.attempted_at < cutoff,
        )
    )
    count = db.session.scalar(
        select(func.count(AuthRateLimitAttempt.id)).where(
            AuthRateLimitAttempt.scope_key == key,
            AuthRateLimitAttempt.attempted_at >= cutoff,
        )
    )
    db.session.commit()
    return int(count or 0) >= max(1, int(max_attempts))


def record_attempt(key: str, *, window_seconds: int) -> int:
    """Persist a failed auth attempt and return current attempt count inside window_seconds."""
    now = utc_now()
    cutoff = now - timedelta(seconds=max(1, int(window_seconds)))
    db.session.execute(
        delete(AuthRateLimitAttempt).where(
            AuthRateLimitAttempt.scope_key == key,
            AuthRateLimitAttempt.attempted_at < cutoff,
        )
    )
    db.session.add(AuthRateLimitAttempt(scope_key=key[:255], attempted_at=now))
    db.session.flush()
    count = db.session.scalar(
        select(func.count(AuthRateLimitAttempt.id)).where(
            AuthRateLimitAttempt.scope_key == key[:255],
            AuthRateLimitAttempt.attempted_at >= cutoff,
        )
    )
    db.session.commit()
    return int(count or 0)


def reset_attempts(key: str) -> None:
    """Clear recorded attempts for a key after a successful authentication."""
    db.session.execute(
        delete(AuthRateLimitAttempt).where(AuthRateLimitAttempt.scope_key == key[:255])
    )
    db.session.commit()


def reset_all() -> None:
    """Clear all stored rate-limit attempts (only safe when an app context is active)."""
    try:
        db.session.execute(delete(AuthRateLimitAttempt))
        db.session.commit()
    except RuntimeError:
        # Outside an active Flask app context before create_app() in tests
        pass
