"""WeeklyReview and CoachInteraction models for reflective behavioral synthesis."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


def _safe_json_loads(raw: str | None, fallback):
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return fallback


class WeeklyReview(TimestampMixin, db.Model):
    """Persisted AI-assisted Weekly Review grounded in an authorized behavioral snapshot."""

    __tablename__ = "weekly_reviews"
    __table_args__ = (
        CheckConstraint(
            "status IN ('generated', 'reviewed')",
            name="ck_weekly_reviews_status",
        ),
        Index("ix_weekly_reviews_user_week", "user_id", "week_start_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    week_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    week_end_date: Mapped[date] = mapped_column(Date, nullable=False)
    authorized_scopes_json: Mapped[str] = mapped_column(Text, nullable=False)
    provider_mode: Mapped[str] = mapped_column(
        String(32),
        default="grounded_local",
        server_default="grounded_local",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="generated",
        server_default="generated",
        nullable=False,
    )
    report_json: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_snapshot_json: Mapped[str] = mapped_column(Text, nullable=False)
    user_reflection_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User")

    @property
    def report_data(self) -> dict:
        """Return parsed structured 7-section weekly review dictionary."""
        parsed = _safe_json_loads(self.report_json, {})
        return parsed if isinstance(parsed, dict) else {}

    @property
    def authorized_scopes(self) -> list[str]:
        """Return the list of data scopes authorized by the user for this review."""
        parsed = _safe_json_loads(self.authorized_scopes_json, [])
        return [str(s) for s in parsed] if isinstance(parsed, list) else []

    @property
    def evidence_snapshot(self) -> dict:
        """Return the sanitized behavioral evidence snapshot used to generate this review."""
        parsed = _safe_json_loads(self.evidence_snapshot_json, {})
        return parsed if isinstance(parsed, dict) else {}


class CoachInteraction(TimestampMixin, db.Model):
    """Persisted reflective Q&A interaction with the Personal Development Coach."""

    __tablename__ = "coach_interactions"
    __table_args__ = (
        Index("ix_coach_interactions_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    question: Mapped[str] = mapped_column(Text, nullable=False)
    intent_topic: Mapped[str] = mapped_column(String(40), nullable=False)
    authorized_scopes_json: Mapped[str] = mapped_column(Text, nullable=False)
    provider_mode: Mapped[str] = mapped_column(
        String(32),
        default="grounded_local",
        server_default="grounded_local",
        nullable=False,
    )
    response_json: Mapped[str] = mapped_column(Text, nullable=False)
    user_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User")

    @property
    def response_data(self) -> dict:
        """Return parsed structured coach reply distinguishing observations and hypotheses."""
        parsed = _safe_json_loads(self.response_json, {})
        return parsed if isinstance(parsed, dict) else {}

    @property
    def authorized_scopes(self) -> list[str]:
        """Return the list of authorized scopes used to answer this question."""
        parsed = _safe_json_loads(self.authorized_scopes_json, [])
        return [str(s) for s in parsed] if isinstance(parsed, list) else []
