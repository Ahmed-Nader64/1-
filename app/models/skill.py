"""Skill and manual evidence-based SkillAssessment models."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin
from app.models.goal import goal_skills

if TYPE_CHECKING:
    from app.models.goal import Goal
    from app.models.identity import Identity
    from app.models.knowledge import LearningRecord
    from app.models.user import User


class Skill(TimestampMixin, db.Model):
    """User-tracked skill whose proficiency is assessed strictly from concrete evidence."""

    __tablename__ = "skills"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_skills_user_name"),
        CheckConstraint(
            "current_level IN ('not_assessed', 'novice', 'developing', 'competent', 'proficient', 'advanced')",
            name="ck_skills_level",
        ),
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
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(
        String(40),
        default="learning",
        server_default="learning",
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    current_level: Mapped[str] = mapped_column(
        String(24),
        default="not_assessed",
        server_default="not_assessed",
        nullable=False,
    )
    last_assessed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User")
    identity: Mapped["Identity | None"] = relationship("Identity")
    goals: Mapped[list["Goal"]] = relationship(
        "Goal",
        secondary=goal_skills,
        back_populates="skills",
    )
    assessments: Mapped[list["SkillAssessment"]] = relationship(
        "SkillAssessment",
        back_populates="skill",
        cascade="all, delete-orphan",
        order_by="SkillAssessment.assessed_date.desc(), SkillAssessment.id.desc()",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Skill id={self.id} name={self.name!r} level={self.current_level!r}>"


class SkillAssessment(TimestampMixin, db.Model):
    """Manual, evidence-backed evaluation of skill progression at a point in time."""

    __tablename__ = "skill_assessments"
    __table_args__ = (
        CheckConstraint(
            "assessed_level IN ('novice', 'developing', 'competent', 'proficient', 'advanced')",
            name="ck_skill_assessments_level",
        ),
        Index("ix_skill_assessments_skill_date", "skill_id", "assessed_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_id: Mapped[int] = mapped_column(
        ForeignKey("skills.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    goal_id: Mapped[int | None] = mapped_column(
        ForeignKey("goals.id", ondelete="SET NULL"),
        nullable=True,
    )
    learning_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("learning_records.id", ondelete="SET NULL"),
        nullable=True,
    )
    assessed_date: Mapped[date] = mapped_column(Date, nullable=False)
    previous_level: Mapped[str | None] = mapped_column(String(24), nullable=True)
    assessed_level: Mapped[str] = mapped_column(String(24), nullable=False)
    evidence_summary: Mapped[str] = mapped_column(Text, nullable=False)
    strengths_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_gap_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User")
    skill: Mapped["Skill"] = relationship("Skill", back_populates="assessments")
    goal: Mapped["Goal | None"] = relationship("Goal")
    learning_record: Mapped["LearningRecord | None"] = relationship("LearningRecord")

    def __repr__(self) -> str:
        return f"<SkillAssessment id={self.id} skill_id={self.skill_id} level={self.assessed_level!r}>"
