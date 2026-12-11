"""User onboarding profile capturing development focus areas, challenges, and initial priorities."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.user import User


class OnboardingProfile(TimestampMixin, db.Model):
    """Stores a user's initial behavioral direction, friction awareness, and priorities."""

    __tablename__ = "onboarding_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    development_areas: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    custom_area: Mapped[str | None] = mapped_column(String(120), nullable=True)
    current_challenges: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    challenge_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    initial_priorities: Mapped[list[str]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        default=list,
        nullable=False,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    user: Mapped["User"] = relationship("User", back_populates="onboarding_profile")

    def __repr__(self) -> str:
        return f"<OnboardingProfile id={self.id} user_id={self.user_id}>"
