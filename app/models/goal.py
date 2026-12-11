"""Goal, GoalMilestone, and goal association models anchoring outcomes to identities."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Table,
    Text,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.habit import Habit
    from app.models.identity import Identity
    from app.models.skill import Skill
    from app.models.task import DailyTask
    from app.models.user import User


goal_habits = Table(
    "goal_habits",
    db.metadata,
    Column(
        "goal_id",
        ForeignKey("goals.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "habit_id",
        ForeignKey("habits.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)

goal_skills = Table(
    "goal_skills",
    db.metadata,
    Column(
        "goal_id",
        ForeignKey("goals.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "skill_id",
        ForeignKey("skills.id", ondelete="CASCADE"),
        primary_key=True,
    ),
)


class Goal(TimestampMixin, db.Model):
    """Represents a short-, medium-, or long-term goal aligned with a user's desired identity."""

    __tablename__ = "goals"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'completed', 'paused', 'abandoned')",
            name="ck_goals_status",
        ),
        CheckConstraint(
            "horizon IN ('short_term', 'medium_term', 'long_term')",
            name="ck_goals_horizon",
        ),
        CheckConstraint(
            "priority IN ('low', 'medium', 'high')",
            name="ck_goals_priority",
        ),
        Index("ix_goals_user_status", "user_id", "status"),
        Index("ix_goals_user_horizon", "user_id", "horizon"),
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
    why_it_matters: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(
        String(40),
        default="personal_growth",
        server_default="personal_growth",
        nullable=False,
    )
    horizon: Mapped[str] = mapped_column(
        String(20),
        default="medium_term",
        server_default="medium_term",
        nullable=False,
    )
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    priority: Mapped[str] = mapped_column(
        String(20),
        default="medium",
        server_default="medium",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default="active",
        nullable=False,
    )
    measurable_outcomes: Mapped[str | None] = mapped_column(Text, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="goals")
    identity: Mapped["Identity | None"] = relationship("Identity")
    tasks: Mapped[list["DailyTask"]] = relationship("DailyTask", back_populates="goal")
    habits: Mapped[list["Habit"]] = relationship(
        "Habit",
        secondary=goal_habits,
        lazy="selectin",
    )
    skills: Mapped[list["Skill"]] = relationship(
        "Skill",
        secondary=goal_skills,
        back_populates="goals",
        lazy="selectin",
    )
    milestones: Mapped[list["GoalMilestone"]] = relationship(
        "GoalMilestone",
        back_populates="goal",
        cascade="all, delete-orphan",
        order_by="GoalMilestone.sort_order.asc(), GoalMilestone.id.asc()",
        lazy="selectin",
    )

    @property
    def outcome_list(self) -> list[str]:
        """Return measurable outcomes split into clean non-empty lines."""
        if not self.measurable_outcomes:
            return []
        return [line.strip() for line in self.measurable_outcomes.splitlines() if line.strip()]

    @property
    def milestone_stats(self) -> dict[str, int | None]:
        """Calculate actual completion strictly from defined milestones."""
        total = len(self.milestones)
        completed = sum(1 for m in self.milestones if m.is_completed)
        progress_pct = round((completed / total) * 100) if total > 0 else None
        return {
            "total": total,
            "completed": completed,
            "progress_pct": progress_pct,
        }

    def __repr__(self) -> str:
        return f"<Goal id={self.id} user_id={self.user_id} title={self.title!r}>"


class GoalMilestone(TimestampMixin, db.Model):
    """Ordered concrete sub-milestone contributing toward a Goal."""

    __tablename__ = "goal_milestones"

    id: Mapped[int] = mapped_column(primary_key=True)
    goal_id: Mapped[int] = mapped_column(
        ForeignKey("goals.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    evidence_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(
        SmallInteger,
        default=0,
        server_default="0",
        nullable=False,
    )
    is_completed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default=false(),
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    goal: Mapped["Goal"] = relationship("Goal", back_populates="milestones")

    def __repr__(self) -> str:
        return f"<GoalMilestone id={self.id} goal_id={self.goal_id} title={self.title!r}>"
