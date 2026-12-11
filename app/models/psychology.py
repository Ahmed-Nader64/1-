"""Psychological Development Engine models (Self-Efficacy, Implementation Intentions, Challenges, Reflections)."""

from __future__ import annotations

from datetime import date, datetime, time
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.commitment import PersonalCommitment
    from app.models.habit import Habit
    from app.models.identity import Identity
    from app.models.user import User


class SelfEfficacyRecord(TimestampMixin, db.Model):
    """Bandura mastery evidence: achievements, difficult tasks completed, and skill growth."""

    __tablename__ = "self_efficacy_records"
    __table_args__ = (
        CheckConstraint(
            "record_type IN ('achievement', 'difficult_task', 'skill_growth')",
            name="ck_self_efficacy_record_type",
        ),
        CheckConstraint(
            "difficulty_faced IS NULL OR (difficulty_faced >= 1 AND difficulty_faced <= 5)",
            name="ck_self_efficacy_difficulty",
        ),
        Index("ix_self_efficacy_user_date", "user_id", "record_date"),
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
    commitment_id: Mapped[int | None] = mapped_column(
        ForeignKey("personal_commitments.id", ondelete="SET NULL"),
        nullable=True,
    )
    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    record_type: Mapped[str] = mapped_column(
        String(24),
        default="achievement",
        server_default="achievement",
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    difficulty_faced: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    what_helped: Mapped[str | None] = mapped_column(Text, nullable=True)
    ability_growth_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User")
    identity: Mapped["Identity | None"] = relationship("Identity")
    habit: Mapped["Habit | None"] = relationship("Habit")
    commitment: Mapped["PersonalCommitment | None"] = relationship("PersonalCommitment")

    def __repr__(self) -> str:
        return f"<SelfEfficacyRecord id={self.id} type={self.record_type!r} title={self.title!r}>"


class ImplementationIntention(TimestampMixin, db.Model):
    """Gollwitzer Implementation Intention: When situation X occurs, I will perform behavior Y."""

    __tablename__ = "implementation_intentions"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'paused', 'archived')",
            name="ck_implementation_intentions_status",
        ),
        Index("ix_intentions_user_status", "user_id", "status"),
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
        index=True,
    )
    trigger_situation: Mapped[str] = mapped_column(String(220), nullable=False)
    intended_behavior: Mapped[str] = mapped_column(String(220), nullable=False)
    location: Mapped[str | None] = mapped_column(String(140), nullable=True)
    planned_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    alternative_plan: Mapped[str | None] = mapped_column(String(240), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default="active",
        nullable=False,
    )
    times_used: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    last_used_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    user: Mapped["User"] = relationship("User")
    identity: Mapped["Identity | None"] = relationship("Identity")
    habit: Mapped["Habit | None"] = relationship("Habit")

    def __repr__(self) -> str:
        return f"<ImplementationIntention id={self.id} trigger={self.trigger_situation!r}>"


class DiscomfortChallenge(TimestampMixin, db.Model):
    """Healthy voluntary discomfort challenge respecting clear physical/mental boundaries."""

    __tablename__ = "discomfort_challenges"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planned', 'completed', 'modified', 'skipped_wisely')",
            name="ck_discomfort_challenges_status",
        ),
        Index("ix_challenges_user_status_date", "user_id", "status", "planned_date"),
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
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    resistance_expected: Mapped[str | None] = mapped_column(String(220), nullable=True)
    healthy_boundary: Mapped[str | None] = mapped_column(String(240), nullable=True)
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20),
        default="planned",
        server_default="planned",
        nullable=False,
    )
    reflection_after: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User")
    identity: Mapped["Identity | None"] = relationship("Identity")

    def __repr__(self) -> str:
        return f"<DiscomfortChallenge id={self.id} title={self.title!r} status={self.status!r}>"


class DailyReflection(TimestampMixin, db.Model):
    """Metacognitive & self-regulation daily reflection log."""

    __tablename__ = "daily_reflections"
    __table_args__ = (
        CheckConstraint(
            "acted_on_priorities IN ('yes', 'mostly', 'partially', 'no')",
            name="ck_daily_reflections_alignment",
        ),
        CheckConstraint(
            "energy_level IS NULL OR (energy_level >= 1 AND energy_level <= 5)",
            name="ck_daily_reflections_energy",
        ),
        CheckConstraint(
            "autonomy_feeling IS NULL OR (autonomy_feeling >= 1 AND autonomy_feeling <= 5)",
            name="ck_daily_reflections_autonomy",
        ),
        UniqueConstraint("user_id", "reflection_date", name="uq_daily_reflections_user_date"),
        Index("ix_daily_reflections_user_date", "user_id", "reflection_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reflection_date: Mapped[date] = mapped_column(Date, nullable=False)
    acted_on_priorities: Mapped[str] = mapped_column(
        String(20),
        default="mostly",
        server_default="mostly",
        nullable=False,
    )
    priorities_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_challenged_me: Mapped[str | None] = mapped_column(Text, nullable=True)
    what_i_learned: Mapped[str | None] = mapped_column(Text, nullable=True)
    accomplished_despite_resistance: Mapped[str | None] = mapped_column(Text, nullable=True)
    tomorrow_improvement: Mapped[str | None] = mapped_column(Text, nullable=True)
    energy_level: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    autonomy_feeling: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)

    user: Mapped["User"] = relationship("User")

    def __repr__(self) -> str:
        return f"<DailyReflection id={self.id} user_id={self.user_id} date={self.reflection_date}>"
