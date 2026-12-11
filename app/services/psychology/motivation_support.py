"""Feature 6: Motivation Support service grounded in Self-Determination Theory (Autonomy, Competence, Purpose)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from app.extensions import db
from app.models.base import utc_now
from app.models.goal import Goal
from app.models.identity import Identity
from app.models.psychology import DailyReflection, SelfEfficacyRecord
from app.services.psychology import (
    PsychologyNotFoundError,
    PsychologyServiceError,
    clean_optional_text,
    validate_optional_links,
)


def list_goals(user_id: int, *, status: str = "active") -> list[Goal]:
    """List user-owned goals filtered by status."""
    stmt = select(Goal).where(Goal.user_id == user_id)
    if status in ("active", "completed", "paused", "abandoned"):
        stmt = stmt.where(Goal.status == status)
    stmt = stmt.order_by(Goal.target_date.asc().nulls_last(), Goal.created_at.desc())
    return list(db.session.scalars(stmt).all())


def create_meaningful_goal(
    user_id: int,
    *,
    title: str,
    description: str | None = None,
    why_it_matters: str | None = None,
    target_date: date | None = None,
    identity_id: int | None = None,
) -> Goal:
    """Create a personally meaningful goal aligned with an identity."""
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 3:
        raise PsychologyServiceError("Goal title must be at least 3 characters.")

    res_id, _, _ = validate_optional_links(user_id, identity_id=identity_id)

    goal = Goal(
        user_id=user_id,
        identity_id=res_id,
        title=cleaned_title[:140],
        description=clean_optional_text(description),
        why_it_matters=clean_optional_text(why_it_matters),
        target_date=target_date,
        status="active",
    )
    db.session.add(goal)
    db.session.commit()
    return goal


def complete_goal(
    user_id: int,
    goal_id: int,
    *,
    completion_date: date,
) -> Goal:
    """Mark a meaningful goal completed and record a Bandura competence achievement."""
    goal = db.session.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    if goal is None:
        raise PsychologyNotFoundError("Goal not found.")

    if goal.status != "completed":
        goal.status = "completed"
        goal.completed_at = utc_now()
        db.session.add(
            SelfEfficacyRecord(
                user_id=user_id,
                identity_id=goal.identity_id,
                record_date=completion_date,
                record_type="achievement",
                title=f"Completed meaningful goal: {goal.title}"[:160],
                what_helped=goal.why_it_matters,
                ability_growth_note="Goal completed through sustained intrinsic effort.",
            )
        )
        db.session.commit()
    return goal


def build_motivation_overview(user_id: int, *, reference_date: date) -> dict:
    """Assemble SDT autonomy, competence, and meaningful-goal context without manipulative metrics."""
    active_goals = list_goals(user_id, status="active")
    completed_goals = list_goals(user_id, status="completed")

    identities_with_purpose = list(
        db.session.scalars(
            select(Identity)
            .where(Identity.user_id == user_id, Identity.is_active.is_(True))
            .order_by(Identity.created_at.desc())
        ).all()
    )

    recent_efficacy = list(
        db.session.scalars(
            select(SelfEfficacyRecord)
            .where(SelfEfficacyRecord.user_id == user_id)
            .order_by(SelfEfficacyRecord.record_date.desc(), SelfEfficacyRecord.id.desc())
            .limit(5)
        ).all()
    )

    recent_reflections = list(
        db.session.scalars(
            select(DailyReflection)
            .where(
                DailyReflection.user_id == user_id,
                DailyReflection.autonomy_feeling.is_not(None),
            )
            .order_by(DailyReflection.reflection_date.desc())
            .limit(14)
        ).all()
    )
    autonomy_scores = [r.autonomy_feeling for r in recent_reflections if r.autonomy_feeling is not None]
    avg_autonomy = round(sum(autonomy_scores) / len(autonomy_scores), 1) if autonomy_scores else None

    return {
        "reference_date": reference_date,
        "active_goals": active_goals,
        "completed_goals": completed_goals,
        "identities_with_purpose": identities_with_purpose,
        "recent_efficacy": recent_efficacy,
        "avg_autonomy": avg_autonomy,
        "autonomy_sample_size": len(autonomy_scores),
    }
