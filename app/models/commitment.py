"""Personal Commitment & Recovery Protocol models for self-trust development."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    false,
    text,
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


class PersonalCommitment(TimestampMixin, db.Model):
    """Represents a realistic, bounded promise linked to an identity, habit, task, or goal."""

    __tablename__ = "personal_commitments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'fulfilled', 'missed', 'rescheduled', 'cancelled', 'excused')",
            name="ck_personal_commitments_status",
        ),
        CheckConstraint(
            "frequency IN ('one_time', 'daily', 'weekly', 'custom')",
            name="ck_personal_commitments_frequency",
        ),
        Index("ix_commitments_user_status_due", "user_id", "status", "due_date"),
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
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("daily_tasks.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    renegotiated_from_id: Mapped[int | None] = mapped_column(
        ForeignKey("personal_commitments.id", ondelete="SET NULL"),
        nullable=True,
    )

    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    success_criteria: Mapped[str] = mapped_column(String(255), nullable=False)
    minimum_effort: Mapped[str | None] = mapped_column(String(240), nullable=True)
    frequency: Mapped[str] = mapped_column(
        String(24),
        default="one_time",
        server_default="one_time",
        nullable=False,
    )
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    original_due_date: Mapped[date] = mapped_column(
        Date,
        default=date.today,
        server_default=text("CURRENT_DATE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default="active",
        nullable=False,
    )
    rescheduled_count: Mapped[int] = mapped_column(
        SmallInteger,
        default=0,
        server_default="0",
        nullable=False,
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    outcome_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    obstacle_tag: Mapped[str | None] = mapped_column(String(40), nullable=True)
    miss_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_legitimate_exception: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="commitments")
    identity: Mapped["Identity | None"] = relationship("Identity")
    goal: Mapped["Goal | None"] = relationship("Goal")
    habit: Mapped["Habit | None"] = relationship("Habit")
    task: Mapped["DailyTask | None"] = relationship("DailyTask")
    renegotiated_from: Mapped["PersonalCommitment | None"] = relationship(
        "PersonalCommitment",
        remote_side=[id],
        foreign_keys=[renegotiated_from_id],
    )
    recovery: Mapped["CommitmentRecovery | None"] = relationship(
        "CommitmentRecovery",
        foreign_keys="CommitmentRecovery.commitment_id",
        back_populates="commitment",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<PersonalCommitment id={self.id} title={self.title!r} status={self.status!r}>"


class CommitmentRecovery(TimestampMixin, db.Model):
    """Structured 5-step non-punitive recovery record after a missed commitment."""

    __tablename__ = "commitment_recoveries"

    id: Mapped[int] = mapped_column(primary_key=True)
    commitment_id: Mapped[int] = mapped_column(
        ForeignKey("personal_commitments.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    what_happened: Mapped[str] = mapped_column(Text, nullable=False)
    obstacle_tag: Mapped[str] = mapped_column(String(40), nullable=False)
    was_unrealistic: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    is_legitimate_exception: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    suggested_adjustment: Mapped[str] = mapped_column(Text, nullable=False)
    recovery_action: Mapped[str] = mapped_column(String(280), nullable=False)
    adjusted_commitment_id: Mapped[int | None] = mapped_column(
        ForeignKey("personal_commitments.id", ondelete="SET NULL"),
        nullable=True,
    )
    recovery_task_id: Mapped[int | None] = mapped_column(
        ForeignKey("daily_tasks.id", ondelete="SET NULL"),
        nullable=True,
    )
    recovery_completed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    commitment: Mapped["PersonalCommitment"] = relationship(
        "PersonalCommitment",
        foreign_keys=[commitment_id],
        back_populates="recovery",
    )
    adjusted_commitment: Mapped["PersonalCommitment | None"] = relationship(
        "PersonalCommitment",
        foreign_keys=[adjusted_commitment_id],
    )
    recovery_task: Mapped["DailyTask | None"] = relationship(
        "DailyTask",
        foreign_keys=[recovery_task_id],
    )

    def __repr__(self) -> str:
        return f"<CommitmentRecovery id={self.id} commitment_id={self.commitment_id}>"
