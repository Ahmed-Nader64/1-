"""User account model for FORGE."""

from __future__ import annotations

from typing import TYPE_CHECKING

from flask_login import UserMixin
from sqlalchemy import Boolean, CheckConstraint, SmallInteger, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.commitment import PersonalCommitment
    from app.models.goal import Goal
    from app.models.habit import Habit
    from app.models.identity import Identity
    from app.models.mastery_evidence import MasteryEvidence
    from app.models.onboarding import OnboardingProfile
    from app.models.task import DailyTask


class User(UserMixin, TimestampMixin, db.Model):
    """Represents a registered FORGE user and their behavioral system preferences."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "weekly_review_day >= 0 AND weekly_review_day <= 6",
            name="ck_users_weekly_review_day",
        ),
        CheckConstraint(
            "default_focus_minutes >= 5 AND default_focus_minutes <= 180",
            name="ck_users_default_focus_minutes",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    weekly_review_day: Mapped[int] = mapped_column(SmallInteger, default=0, nullable=False)
    default_focus_minutes: Mapped[int] = mapped_column(SmallInteger, default=25, nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active_account: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    identities: Mapped[list["Identity"]] = relationship(
        "Identity",
        back_populates="user",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    onboarding_profile: Mapped["OnboardingProfile | None"] = relationship(
        "OnboardingProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    habits: Mapped[list["Habit"]] = relationship(
        "Habit",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    mastery_evidence: Mapped[list["MasteryEvidence"]] = relationship(
        "MasteryEvidence",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    goals: Mapped[list["Goal"]] = relationship(
        "Goal",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    commitments: Mapped[list["PersonalCommitment"]] = relationship(
        "PersonalCommitment",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    tasks: Mapped[list["DailyTask"]] = relationship(
        "DailyTask",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def is_active(self) -> bool:
        """Expose account status to Flask-Login."""
        return self.is_active_account

    def set_password(self, raw_password: str) -> None:
        """Hash and store a user password using Werkzeug's secure hash."""
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        """Verify a raw password against the stored password hash."""
        return check_password_hash(self.password_hash, raw_password)

    def __repr__(self) -> str:
        return f"<User id={self.id} email={self.email!r}>"
