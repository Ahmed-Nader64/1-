"""Focus Session model for intentional deep work tracking."""

from __future__ import annotations

import json
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.goal import Goal
    from app.models.habit import Habit
    from app.models.identity import Identity
    from app.models.task import DailyTask
    from app.models.user import User


class FocusSession(TimestampMixin, db.Model):
    """Represents a timed focus session linked optionally to an identity, habit, or goal."""

    __tablename__ = "focus_sessions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'interrupted', 'aborted')",
            name="ck_focus_sessions_status",
        ),
        CheckConstraint(
            "session_type IN ('pomodoro', 'custom', 'short_break', 'long_break')",
            name="ck_focus_sessions_type",
        ),
        CheckConstraint(
            "planned_minutes >= 1 AND planned_minutes <= 240",
            name="ck_focus_sessions_planned_minutes",
        ),
        CheckConstraint(
            "actual_minutes >= 0",
            name="ck_focus_sessions_actual_minutes",
        ),
        CheckConstraint(
            "interruption_count >= 0",
            name="ck_focus_sessions_interruptions",
        ),
        Index("ix_focus_user_date", "user_id", "session_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    identity_id: Mapped[int | None] = mapped_column(
        ForeignKey("identities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    habit_id: Mapped[int | None] = mapped_column(
        ForeignKey("habits.id", ondelete="SET NULL"),
        nullable=True,
    )
    goal_id: Mapped[int | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"),
        nullable=True,
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("daily_tasks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    session_type: Mapped[str] = mapped_column(
        String(20),
        default="pomodoro",
        server_default="pomodoro",
        nullable=False,
    )
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    intention_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    planned_minutes: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    actual_minutes: Mapped[int] = mapped_column(
        SmallInteger,
        default=0,
        server_default="0",
        nullable=False,
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default="completed",
        server_default="completed",
        nullable=False,
    )
    obstacle_tag: Mapped[str | None] = mapped_column(String(40), nullable=True)
    outcome_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    interruption_count: Mapped[int] = mapped_column(
        SmallInteger,
        default=0,
        server_default="0",
        nullable=False,
    )
    interruption_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User")
    identity: Mapped["Identity | None"] = relationship("Identity")
    habit: Mapped["Habit | None"] = relationship("Habit")
    goal: Mapped["Goal | None"] = relationship("Goal")
    task: Mapped["DailyTask | None"] = relationship("DailyTask")

    @property
    def interruption_list(self) -> list[dict[str, str]]:
        """Parse stored interruption notes JSON safely into a list of dicts."""
        if not self.interruption_notes:
            return []
        try:
            parsed = json.loads(self.interruption_notes)
            if isinstance(parsed, list):
                return [
                    {
                        "at": str(item.get("at", "")) if isinstance(item, dict) else "",
                        "note": str(item.get("note", "")) if isinstance(item, dict) else str(item),
                    }
                    for item in parsed
                ]
        except (ValueError, TypeError):
            pass
        return [{"at": "", "note": line.strip()} for line in self.interruption_notes.splitlines() if line.strip()]

    def __repr__(self) -> str:
        return f"<FocusSession id={self.id} date={self.session_date} mins={self.actual_minutes}>"
