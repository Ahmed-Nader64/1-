"""Feature 4: Discomfort Challenges service (healthy resistance practice with explicit boundaries)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from app.domain.constants import CHALLENGE_STATUSES
from app.extensions import db
from app.models.base import utc_now
from app.models.mastery_evidence import MasteryEvidence
from app.models.psychology import DiscomfortChallenge, SelfEfficacyRecord
from app.services.psychology import (
    PsychologyNotFoundError,
    PsychologyServiceError,
    clean_optional_text,
    validate_optional_links,
)


def list_challenges(user_id: int, *, status: str = "all") -> list[DiscomfortChallenge]:
    """List a user's optional discomfort challenges."""
    stmt = select(DiscomfortChallenge).where(DiscomfortChallenge.user_id == user_id)
    if status in CHALLENGE_STATUSES:
        stmt = stmt.where(DiscomfortChallenge.status == status)
    stmt = stmt.order_by(DiscomfortChallenge.planned_date.desc(), DiscomfortChallenge.id.desc())
    return list(db.session.scalars(stmt).all())


def get_challenge_for_user(user_id: int, challenge_id: int) -> DiscomfortChallenge:
    """Fetch a DiscomfortChallenge strictly scoped to user_id."""
    challenge = db.session.scalar(
        select(DiscomfortChallenge).where(
            DiscomfortChallenge.id == challenge_id,
            DiscomfortChallenge.user_id == user_id,
        )
    )
    if challenge is None:
        raise PsychologyNotFoundError("Discomfort challenge not found.")
    return challenge


def create_challenge(
    user_id: int,
    *,
    title: str,
    planned_date: date,
    resistance_expected: str | None = None,
    healthy_boundary: str | None = None,
    identity_id: int | None = None,
) -> DiscomfortChallenge:
    """Create a voluntary discomfort challenge with an explicit healthy limit."""
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 3:
        raise PsychologyServiceError("Challenge title must be at least 3 characters.")

    res_id, _, _ = validate_optional_links(user_id, identity_id=identity_id)

    challenge = DiscomfortChallenge(
        user_id=user_id,
        identity_id=res_id,
        title=cleaned_title[:160],
        resistance_expected=clean_optional_text(resistance_expected),
        healthy_boundary=clean_optional_text(healthy_boundary),
        planned_date=planned_date,
        status="planned",
    )
    db.session.add(challenge)
    db.session.commit()
    return challenge


def resolve_challenge(
    user_id: int,
    challenge_id: int,
    *,
    status: str,
    reflection_after: str | None = None,
    reference_date: date,
    add_to_efficacy: bool = True,
) -> DiscomfortChallenge:
    """Resolve a discomfort challenge as completed, modified, or skipped_wisely."""
    if status not in ("completed", "modified", "skipped_wisely"):
        raise PsychologyServiceError("Invalid challenge outcome.")

    challenge = get_challenge_for_user(user_id, challenge_id)
    challenge.status = status
    challenge.reflection_after = clean_optional_text(reflection_after)
    challenge.completed_at = utc_now() if status in ("completed", "modified") else None

    if status == "completed" and add_to_efficacy:
        db.session.add(
            SelfEfficacyRecord(
                user_id=user_id,
                identity_id=challenge.identity_id,
                record_date=reference_date,
                record_type="difficult_task",
                title=f"Acted through resistance: {challenge.title}"[:160],
                difficulty_faced=4,
                what_helped=clean_optional_text(reflection_after),
                ability_growth_note="Chose priority over temporary resistance within healthy boundaries.",
            )
        )
        if challenge.identity_id:
            db.session.add(
                MasteryEvidence(
                    user_id=user_id,
                    identity_id=challenge.identity_id,
                    evidence_date=reference_date,
                    source_type="manual",
                    summary=f"Discomfort challenge completed: {challenge.title}"[:280],
                    note=clean_optional_text(reflection_after),
                )
            )

    db.session.commit()
    return challenge
