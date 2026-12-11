"""Bandura Mastery Evidence ledger recording concrete behavioral proof for identities."""

from __future__ import annotations

from datetime import date
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.base import TimestampMixin

if TYPE_CHECKING:
    from app.models.commitment import PersonalCommitment
    from app.models.habit import Habit
    from app.models.identity import Identity
    from app.models.user import User


class MasteryEvidence(TimestampMixin, db.Model):
    """Stores concrete behavioral evidence supporting a user's desired identity."""

    __tablename__ = "mastery_evidence"
    __table_args__ = (
        CheckConstraint(
            "source_type IN ('manual', 'habit', 'commitment', 'focus_session', 'recovery', 'reflection')",
            name="ck_mastery_evidence_source_type",
        ),
        Index("ix_mastery_evidence_identity_date", "identity_id", "evidence_date"),
        Index("ix_mastery_evidence_user_date", "user_id", "evidence_date"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    identity_id: Mapped[int] = mapped_column(
        ForeignKey("identities.id", ondelete="CASCADE"),
        nullable=False,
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
    evidence_date: Mapped[date] = mapped_column(Date, nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(24),
        default="manual",
        server_default="manual",
        nullable=False,
    )
    summary: Mapped[str] = mapped_column(String(280), nullable=False)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="mastery_evidence")
    identity: Mapped["Identity"] = relationship("Identity", back_populates="evidence_entries")
    habit: Mapped["Habit | None"] = relationship("Habit", back_populates="evidence_entries")
    commitment: Mapped["PersonalCommitment | None"] = relationship("PersonalCommitment")

    def __repr__(self) -> str:
        return f"<MasteryEvidence id={self.id} identity_id={self.identity_id} date={self.evidence_date}>"
