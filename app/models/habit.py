"""Habit Management models: habits, effective-dated schedules, revisions, stacking, and logs."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.constants import format_schedule_summary
from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.identity import Identity
    from app.models.mastery_evidence import MasteryEvidence
    from app.models.user import User


class Habit(TimestampMixin, db.Model):
    """Represents a concrete recurring behavior designed using Atomic Habits principles."""

    __tablename__ = "habits"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'paused', 'graduated', 'archived')",
            name="ck_habits_status",
        ),
        CheckConstraint(
            "schedule_type IN ('daily', 'specific_weekdays', 'times_per_week', 'interval_days')",
            name="ck_habits_schedule_type",
        ),
        CheckConstraint(
            "habit_type IN ('completion', 'duration', 'quantity', 'frequency', 'abstinence')",
            name="ck_habits_habit_type",
        ),
        CheckConstraint(
            "difficulty IN ('very_easy', 'easy', 'moderate', 'challenging', 'hard')",
            name="ck_habits_difficulty",
        ),
        Index("ix_habits_user_status", "user_id", "status"),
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
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(
        String(40),
        default="personal_growth",
        server_default="personal_growth",
        nullable=False,
    )
    habit_type: Mapped[str] = mapped_column(
        String(24),
        default="completion",
        server_default="completion",
        nullable=False,
    )
    start_date: Mapped[date] = mapped_column(
        Date,
        default=date.today,
        server_default=text("CURRENT_DATE"),
        nullable=False,
    )
    target_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    minimum_version: Mapped[str] = mapped_column(String(200), nullable=False)
    difficulty: Mapped[str] = mapped_column(
        String(20),
        default="moderate",
        server_default="moderate",
        nullable=False,
    )
    schedule_type: Mapped[str] = mapped_column(
        String(24),
        default="daily",
        server_default="daily",
        nullable=False,
    )

    # Atomic Habits Four Laws: Obvious, Attractive, Easy, Satisfying
    cue_trigger: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cue_location: Mapped[str | None] = mapped_column(String(140), nullable=True)
    routine_steps: Mapped[str | None] = mapped_column(Text, nullable=True)
    motivation_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    environment_setup: Mapped[str | None] = mapped_column(Text, nullable=True)
    reward_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Bad Habit / Abstinence Redesign (Inversion of the Four Laws)
    bad_habit_trigger: Mapped[str | None] = mapped_column(Text, nullable=True)
    environment_change: Mapped[str | None] = mapped_column(Text, nullable=True)
    friction_plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    alternative_behavior: Mapped[str | None] = mapped_column(Text, nullable=True)

    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default="active",
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="habits")
    identity: Mapped["Identity | None"] = relationship("Identity", back_populates="habits")
    evidence_entries: Mapped[list["MasteryEvidence"]] = relationship(
        "MasteryEvidence",
        back_populates="habit",
    )
    schedules: Mapped[list["HabitSchedule"]] = relationship(
        "HabitSchedule",
        back_populates="habit",
        cascade="all, delete-orphan",
        order_by="HabitSchedule.effective_from.desc(), HabitSchedule.id.desc()",
        lazy="selectin",
    )
    revisions: Mapped[list["HabitRevision"]] = relationship(
        "HabitRevision",
        back_populates="habit",
        cascade="all, delete-orphan",
        order_by="HabitRevision.created_at.desc(), HabitRevision.id.desc()",
    )
    logs: Mapped[list["HabitLog"]] = relationship(
        "HabitLog",
        back_populates="habit",
        cascade="all, delete-orphan",
        order_by="HabitLog.log_date.desc(), HabitLog.created_at.desc()",
    )
    outgoing_stacks: Mapped[list["HabitStack"]] = relationship(
        "HabitStack",
        foreign_keys="HabitStack.anchor_habit_id",
        back_populates="anchor_habit",
        cascade="all, delete-orphan",
        order_by="HabitStack.sort_order.asc(), HabitStack.id.asc()",
    )
    incoming_stacks: Mapped[list["HabitStack"]] = relationship(
        "HabitStack",
        foreign_keys="HabitStack.stacked_habit_id",
        back_populates="stacked_habit",
        cascade="all, delete-orphan",
        order_by="HabitStack.sort_order.asc(), HabitStack.id.asc()",
    )

    @property
    def active_schedule(self) -> HabitSchedule | None:
        """Return the currently active schedule record, or the latest if none is open."""
        for sched in self.schedules:
            if sched.effective_to is None:
                return sched
        return self.schedules[0] if self.schedules else None

    @property
    def schedule_summary(self) -> str:
        """Return a readable summary of the active schedule."""
        sched = self.active_schedule
        if sched is None:
            return format_schedule_summary(self.schedule_type)
        return sched.summary

    @property
    def target_display(self) -> str:
        """Return a formatted target string appropriate for the habit type."""
        if self.target_value is not None:
            formatted_num = (
                str(int(self.target_value))
                if float(self.target_value).is_integer()
                else f"{self.target_value:g}"
            )
            unit = (self.target_unit or "").strip()
            return f"{formatted_num} {unit}".strip()
        if self.habit_type == "abstinence":
            return "Abstain / replace"
        return "Complete"

    def __repr__(self) -> str:
        return f"<Habit id={self.id} user_id={self.user_id} title={self.title!r}>"


class HabitSchedule(TimestampMixin, db.Model):
    """Effective-dated habit schedule & reminder configuration preserving historical cadence."""

    __tablename__ = "habit_schedules"
    __table_args__ = (
        CheckConstraint(
            "schedule_type IN ('daily', 'specific_weekdays', 'times_per_week', 'interval_days')",
            name="ck_habit_schedules_type",
        ),
        CheckConstraint(
            "times_per_week IS NULL OR (times_per_week >= 1 AND times_per_week <= 7)",
            name="ck_habit_schedules_times_per_week",
        ),
        CheckConstraint(
            "interval_days IS NULL OR (interval_days >= 1 AND interval_days <= 365)",
            name="ck_habit_schedules_interval_days",
        ),
        Index("ix_habit_schedules_habit_effective", "habit_id", "effective_from"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    schedule_type: Mapped[str] = mapped_column(String(24), nullable=False)
    weekdays_mask: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    times_per_week: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    interval_days: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    preferred_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    reminder_enabled: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=text("false"),
        nullable=False,
    )
    reminder_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    change_note: Mapped[str | None] = mapped_column(String(200), nullable=True)

    habit: Mapped["Habit"] = relationship("Habit", back_populates="schedules")

    @property
    def summary(self) -> str:
        return format_schedule_summary(
            self.schedule_type,
            weekdays_mask=self.weekdays_mask,
            times_per_week=self.times_per_week,
            interval_days=self.interval_days,
            preferred_time=self.preferred_time,
        )

    def __repr__(self) -> str:
        return f"<HabitSchedule id={self.id} habit_id={self.habit_id} type={self.schedule_type!r}>"


class HabitRevision(TimestampMixin, db.Model):
    """Append-only audit trail of target, schedule, status, and design changes."""

    __tablename__ = "habit_revisions"
    __table_args__ = (
        CheckConstraint(
            "revision_type IN ('created', 'target_change', 'reschedule', 'design_update', 'status_change')",
            name="ck_habit_revisions_type",
        ),
        Index("ix_habit_revisions_habit_date", "habit_id", "effective_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    effective_date: Mapped[date] = mapped_column(Date, nullable=False)
    revision_type: Mapped[str] = mapped_column(String(24), nullable=False)
    target_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    minimum_version: Mapped[str] = mapped_column(String(200), nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    schedule_summary: Mapped[str | None] = mapped_column(String(160), nullable=True)
    change_reason: Mapped[str | None] = mapped_column(String(280), nullable=True)

    habit: Mapped["Habit"] = relationship("Habit", back_populates="revisions")

    def __repr__(self) -> str:
        return f"<HabitRevision id={self.id} habit_id={self.habit_id} type={self.revision_type!r}>"


class HabitStack(TimestampMixin, db.Model):
    """Directed edge linking an anchor habit to a follow-on habit (After X -> Y)."""

    __tablename__ = "habit_stacks"
    __table_args__ = (
        CheckConstraint("anchor_habit_id <> stacked_habit_id", name="ck_habit_stacks_no_self"),
        UniqueConstraint("anchor_habit_id", "stacked_habit_id", name="uq_habit_stacks_pair"),
        Index("ix_habit_stacks_user_anchor", "user_id", "anchor_habit_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    anchor_habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"),
        nullable=False,
    )
    stacked_habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"),
        nullable=False,
    )
    transition_cue: Mapped[str | None] = mapped_column(String(200), nullable=True)
    sort_order: Mapped[int] = mapped_column(
        SmallInteger,
        default=0,
        server_default="0",
        nullable=False,
    )

    anchor_habit: Mapped["Habit"] = relationship(
        "Habit",
        foreign_keys=[anchor_habit_id],
        back_populates="outgoing_stacks",
    )
    stacked_habit: Mapped["Habit"] = relationship(
        "Habit",
        foreign_keys=[stacked_habit_id],
        back_populates="incoming_stacks",
    )

    def __repr__(self) -> str:
        return f"<HabitStack id={self.id} {self.anchor_habit_id}->{self.stacked_habit_id}>"


class HabitLog(TimestampMixin, db.Model):
    """Historical behavioral log capturing immutable target/minimum snapshots at log time."""

    __tablename__ = "habit_logs"
    __table_args__ = (
        UniqueConstraint("habit_id", "log_date", name="uq_habit_logs_habit_date"),
        CheckConstraint(
            "status IN ('in_progress', 'completed', 'minimum_version', 'partially_completed', 'skipped_intentionally', 'missed')",
            name="ck_habit_logs_status",
        ),
        CheckConstraint(
            "experienced_difficulty IS NULL OR (experienced_difficulty >= 1 AND experienced_difficulty <= 5)",
            name="ck_habit_logs_experienced_difficulty",
        ),
        Index("ix_habit_logs_user_date", "user_id", "log_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    habit_id: Mapped[int] = mapped_column(
        ForeignKey("habits.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    log_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    achieved_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    experienced_difficulty: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    # Immutable snapshots so future habit edits never rewrite past tracking history
    habit_type_snapshot: Mapped[str] = mapped_column(String(24), nullable=False)
    target_snapshot_value: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_snapshot_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    minimum_version_snapshot: Mapped[str] = mapped_column(String(200), nullable=False)

    obstacle_tag: Mapped[str | None] = mapped_column(String(40), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    habit: Mapped["Habit"] = relationship("Habit", back_populates="logs")

    @property
    def target_snapshot_display(self) -> str:
        """Return the formatted target as it existed when this entry was recorded."""
        if self.target_snapshot_value is not None:
            formatted_num = (
                str(int(self.target_snapshot_value))
                if float(self.target_snapshot_value).is_integer()
                else f"{self.target_snapshot_value:g}"
            )
            unit = (self.target_snapshot_unit or "").strip()
            return f"{formatted_num} {unit}".strip()
        if self.habit_type_snapshot == "abstinence":
            return "Abstain"
        return "Complete"

    def __repr__(self) -> str:
        return f"<HabitLog id={self.id} habit_id={self.habit_id} date={self.log_date} status={self.status!r}>"
