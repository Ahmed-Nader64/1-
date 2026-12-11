"""Database-backed sliding-window authentication rate-limit attempt model."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db
from app.models.base import utc_now


class AuthRateLimitAttempt(db.Model):
    """Stores failed login attempt timestamps keyed by client IP and normalized email."""

    __tablename__ = "auth_rate_limit_attempts"
    __table_args__ = (
        Index("ix_auth_rate_limit_scope_time", "scope_key", "attempted_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    scope_key: Mapped[str] = mapped_column(String(255), nullable=False)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
