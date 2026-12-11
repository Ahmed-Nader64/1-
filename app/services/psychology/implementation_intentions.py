"""Feature 3: Implementation Intentions service (When X occurs, I will perform Y)."""

from __future__ import annotations

from datetime import date, time

from sqlalchemy import select

from app.domain.constants import INTENTION_STATUSES
from app.extensions import db
from app.models.psychology import ImplementationIntention
from app.services.psychology import (
    PsychologyNotFoundError,
    PsychologyServiceError,
    clean_optional_text,
    validate_optional_links,
)


def list_intentions(user_id: int, *, status: str = "active") -> list[ImplementationIntention]:
    """List a user's implementation intentions filtered by lifecycle status."""
    stmt = select(ImplementationIntention).where(ImplementationIntention.user_id == user_id)
    if status in INTENTION_STATUSES:
        stmt = stmt.where(ImplementationIntention.status == status)
    stmt = stmt.order_by(ImplementationIntention.created_at.desc(), ImplementationIntention.id.desc())
    return list(db.session.scalars(stmt).all())


def get_intention_for_user(user_id: int, intention_id: int) -> ImplementationIntention:
    """Fetch an ImplementationIntention strictly scoped to user_id."""
    row = db.session.scalar(
        select(ImplementationIntention).where(
            ImplementationIntention.id == intention_id,
            ImplementationIntention.user_id == user_id,
        )
    )
    if row is None:
        raise PsychologyNotFoundError("Implementation intention not found.")
    return row


def create_intention(
    user_id: int,
    *,
    trigger_situation: str,
    intended_behavior: str,
    location: str | None = None,
    planned_time: time | None = None,
    alternative_plan: str | None = None,
    identity_id: int | None = None,
    habit_id: int | None = None,
) -> ImplementationIntention:
    """Create a concrete When/If-Then implementation intention."""
    trigger = (trigger_situation or "").strip()
    behavior = (intended_behavior or "").strip()
    if len(trigger) < 3:
        raise PsychologyServiceError("Please specify the trigger situation (When X occurs...).")
    if len(behavior) < 3:
        raise PsychologyServiceError("Please specify the intended behavior (...I will do Y).")

    res_id, res_habit, _ = validate_optional_links(
        user_id,
        identity_id=identity_id,
        habit_id=habit_id,
    )

    intention = ImplementationIntention(
        user_id=user_id,
        identity_id=res_id,
        habit_id=res_habit,
        trigger_situation=trigger[:220],
        intended_behavior=behavior[:220],
        location=clean_optional_text(location),
        planned_time=planned_time,
        alternative_plan=clean_optional_text(alternative_plan),
        status="active",
    )
    db.session.add(intention)
    db.session.commit()
    return intention


def record_intention_used(
    user_id: int,
    intention_id: int,
    *,
    used_date: date,
) -> ImplementationIntention:
    """Increment usage counter when the user applies an implementation intention."""
    intention = get_intention_for_user(user_id, intention_id)
    intention.times_used += 1
    intention.last_used_date = used_date
    db.session.commit()
    return intention


def change_intention_status(
    user_id: int,
    intention_id: int,
    *,
    status: str,
) -> ImplementationIntention:
    """Pause, reactivate, or archive an implementation intention."""
    if status not in INTENTION_STATUSES:
        raise PsychologyServiceError("Invalid intention status.")
    intention = get_intention_for_user(user_id, intention_id)
    intention.status = status
    db.session.commit()
    return intention
