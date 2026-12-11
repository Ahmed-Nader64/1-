"""Desired Identity model (Atomic Habits identity-based anchor)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.habit import Habit
    from app.models.mastery_evidence import MasteryEvidence
    from app.models.user import User


class Identity(TimestampMixin, db.Model):
    """Represents a desired personal identity that behaviors cast votes toward."""

    __tablename__ = "identities"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'evolving', 'archived')",
            name="ck_identities_status",
        ),
        Index("ix_identities_user_active", "user_id", "is_active"),
        Index("ix_identities_user_status", "user_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    statement: Mapped[str] = mapped_column(String(255), default="", server_default="", nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    why_it_matters: Mapped[str | None] = mapped_column(Text, nullable=True)
    who_it_serves: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str] = mapped_column(
        String(40),
        default="personal_growth",
        server_default="personal_growth",
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(20),
        default="active",
        server_default="active",
        nullable=False,
    )
    supporting_behaviors: Mapped[str | None] = mapped_column(Text, nullable=True)
    color_hex: Mapped[str] = mapped_column(String(7), default="#1E40AF", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    user: Mapped["User"] = relationship("User", back_populates="identities")
    habits: Mapped[list["Habit"]] = relationship(
        "Habit",
        back_populates="identity",
        lazy="selectin",
    )
    evidence_entries: Mapped[list["MasteryEvidence"]] = relationship(
        "MasteryEvidence",
        back_populates="identity",
        cascade="all, delete-orphan",
        order_by="MasteryEvidence.evidence_date.desc(), MasteryEvidence.created_at.desc()",
        lazy="selectin",
    )

    @property
    def behavior_list(self) -> list[str]:
        """Return supporting behaviors as a clean list of non-empty lines."""
        if not self.supporting_behaviors:
            return []
        return [line.strip() for line in self.supporting_behaviors.splitlines() if line.strip()]

    def __repr__(self) -> str:
        return f"<Identity id={self.id} user_id={self.user_id} name={self.name!r}>"
