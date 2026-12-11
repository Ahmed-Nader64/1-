from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import Date, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.focus_session import FocusSession
    from app.models.goal import Goal
    from app.models.habit import Habit
    from app.models.identity import Identity
    from app.models.user import User


def _split_lines(value: str | None) -> list[str]:
    if not value:
        return []
    return [line.strip() for line in value.splitlines() if line.strip()]


class LearningRecord(TimestampMixin, db.Model):
    """Lightweight personal learning record connected to identities, goals, habits, and focus."""

    __tablename__ = "learning_records"
    __table_args__ = (
        Index("ix_learning_user_date", "user_id", "completion_date"),
        Index("ix_learning_user_subject", "user_id", "subject"),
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
    goal_id: Mapped[int | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    habit_id: Mapped[int | None] = mapped_column(
        ForeignKey("habits.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    focus_session_id: Mapped[int | None] = mapped_column(
        ForeignKey("focus_sessions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    subject: Mapped[str] = mapped_column(String(120), nullable=False)
    topic: Mapped[str] = mapped_column(String(200), nullable=False)
    learning_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_takeaways: Mapped[str | None] = mapped_column(Text, nullable=True)
    questions: Mapped[str | None] = mapped_column(Text, nullable=True)
    practical_applications: Mapped[str | None] = mapped_column(Text, nullable=True)
    related_skills: Mapped[str | None] = mapped_column(String(300), nullable=True)
    completion_date: Mapped[date] = mapped_column(Date, nullable=False)

    user: Mapped["User"] = relationship("User")
    identity: Mapped["Identity | None"] = relationship("Identity")
    goal: Mapped["Goal | None"] = relationship("Goal")
    habit: Mapped["Habit | None"] = relationship("Habit")
    focus_session: Mapped["FocusSession | None"] = relationship("FocusSession")

    @property
    def takeaway_list(self) -> list[str]:
        """Return key takeaways as trimmed non-empty lines."""
        return _split_lines(self.key_takeaways)

    @property
    def question_list(self) -> list[str]:
        """Return open questions as trimmed non-empty lines."""
        return _split_lines(self.questions)

    @property
    def skill_list(self) -> list[str]:
        """Return comma-separated skills as a normalized list."""
        if not self.related_skills:
            return []
        return [s.strip() for s in self.related_skills.split(",") if s.strip()]
