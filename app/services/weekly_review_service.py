"""Weekly Review and AI Coach orchestration service with consent & deletion controls."""

from __future__ import annotations

import json
from datetime import date, timedelta

from sqlalchemy import select

from app.extensions import db
from app.models.base import utc_now
from app.models.review import CoachInteraction, WeeklyReview
from app.models.user import User
from app.services.coach_engine import (
    build_authorized_evidence_snapshot,
    normalize_authorized_scopes,
    synthesize_coach_answer,
    synthesize_weekly_review,
)
from app.services.timezone_service import local_today


class ReviewServiceError(ValueError):
    """Raised when consent, scopes, or review inputs are invalid."""


class ReviewNotFoundError(LookupError):
    """Raised when a weekly review or coach interaction is not found for the user."""


def default_review_week_bounds(today_local: date) -> tuple[date, date]:
    """Return Monday..Sunday bounds containing today_local."""
    monday = today_local - timedelta(days=today_local.weekday())
    return monday, monday + timedelta(days=6)


def generate_weekly_review(
    user: User,
    *,
    week_start: date,
    authorized_scopes: list[str] | tuple[str, ...],
    consent_confirmed: bool,
    ai_config: dict | None = None,
) -> WeeklyReview:
    """Build an authorized PII-free behavioral snapshot and persist a 7-section WeeklyReview."""
    if not consent_confirmed:
        raise ReviewServiceError(
            "Explicit authorization is required before FORGE analyzes your behavioral history."
        )
    scopes = normalize_authorized_scopes(authorized_scopes)
    if not scopes:
        raise ReviewServiceError("Select at least one behavioral data category to include in the review.")

    week_end = week_start + timedelta(days=6)
    snapshot = build_authorized_evidence_snapshot(
        user,
        start_date=week_start,
        end_date=week_end,
        authorized_scopes=scopes,
    )
    cfg = ai_config or {}
    report_data, provider_mode = synthesize_weekly_review(
        snapshot,
        scopes,
        api_url=cfg.get("FORGE_AI_API_URL"),
        api_key=cfg.get("FORGE_AI_API_KEY"),
        model=cfg.get("FORGE_AI_MODEL"),
    )

    review = WeeklyReview(
        user_id=user.id,
        week_start_date=week_start,
        week_end_date=week_end,
        authorized_scopes_json=json.dumps(scopes),
        provider_mode=provider_mode,
        status="generated",
        report_json=json.dumps(report_data),
        evidence_snapshot_json=json.dumps(snapshot),
    )
    db.session.add(review)
    db.session.commit()
    return review


def list_weekly_reviews(user_id: int, *, limit: int = 30) -> list[WeeklyReview]:
    """List a user's generated Weekly Reviews ordered newest first."""
    stmt = (
        select(WeeklyReview)
        .where(WeeklyReview.user_id == user_id)
        .order_by(WeeklyReview.week_start_date.desc(), WeeklyReview.id.desc())
        .limit(limit)
    )
    return list(db.session.scalars(stmt).all())


def get_weekly_review_for_user(user_id: int, review_id: int) -> WeeklyReview:
    """Return a single WeeklyReview owned by user_id or raise ReviewNotFoundError."""
    review = db.session.scalar(
        select(WeeklyReview).where(WeeklyReview.id == review_id, WeeklyReview.user_id == user_id)
    )
    if review is None:
        raise ReviewNotFoundError("Weekly review was not found.")
    return review


def mark_weekly_review_reviewed(
    user_id: int,
    review_id: int,
    *,
    user_reflection_note: str | None = None,
) -> WeeklyReview:
    """Save the user's reflection note and mark the Weekly Review as reviewed."""
    review = get_weekly_review_for_user(user_id, review_id)
    cleaned = user_reflection_note.strip() if user_reflection_note else None
    review.user_reflection_note = cleaned or None
    review.status = "reviewed"
    review.reviewed_at = utc_now()
    db.session.commit()
    return review


def delete_weekly_review(user_id: int, review_id: int) -> None:
    """Permanently delete a Weekly Review report owned by user_id."""
    review = get_weekly_review_for_user(user_id, review_id)
    db.session.delete(review)
    db.session.commit()


def ask_personal_coach(
    user: User,
    *,
    question: str,
    authorized_scopes: list[str] | tuple[str, ...],
    consent_confirmed: bool,
    lookback_days: int = 28,
    ai_config: dict | None = None,
) -> CoachInteraction:
    """Analyze authorized behavioral history to answer a reflective coaching question."""
    if not consent_confirmed:
        raise ReviewServiceError(
            "Explicit authorization is required before the coach can inspect your behavioral history."
        )
    cleaned_q = (question or "").strip()
    if len(cleaned_q) < 4:
        raise ReviewServiceError("Please enter a question of at least 4 characters.")

    scopes = normalize_authorized_scopes(authorized_scopes)
    if not scopes:
        raise ReviewServiceError("Select at least one behavioral data scope for the coach to read.")

    bounded_days = max(7, min(90, int(lookback_days)))
    end_date = local_today(user.timezone)
    start_date = end_date - timedelta(days=bounded_days - 1)

    snapshot = build_authorized_evidence_snapshot(
        user,
        start_date=start_date,
        end_date=end_date,
        authorized_scopes=scopes,
    )
    cfg = ai_config or {}
    intent_topic, response_data, provider_mode = synthesize_coach_answer(
        cleaned_q,
        snapshot,
        scopes,
        api_url=cfg.get("FORGE_AI_API_URL"),
        api_key=cfg.get("FORGE_AI_API_KEY"),
        model=cfg.get("FORGE_AI_MODEL"),
    )

    interaction = CoachInteraction(
        user_id=user.id,
        question=cleaned_q[:1000],
        intent_topic=intent_topic,
        authorized_scopes_json=json.dumps(scopes),
        provider_mode=provider_mode,
        response_json=json.dumps(response_data),
    )
    db.session.add(interaction)
    db.session.commit()
    return interaction


def list_coach_interactions(user_id: int, *, limit: int = 30) -> list[CoachInteraction]:
    """List a user's saved AI Coach Q&A interactions newest first."""
    stmt = (
        select(CoachInteraction)
        .where(CoachInteraction.user_id == user_id)
        .order_by(CoachInteraction.created_at.desc(), CoachInteraction.id.desc())
        .limit(limit)
    )
    return list(db.session.scalars(stmt).all())


def delete_coach_interaction(user_id: int, interaction_id: int) -> None:
    """Delete a single CoachInteraction owned by user_id."""
    row = db.session.scalar(
        select(CoachInteraction).where(
            CoachInteraction.id == interaction_id,
            CoachInteraction.user_id == user_id,
        )
    )
    if row is None:
        raise ReviewNotFoundError("Coach interaction was not found.")
    db.session.delete(row)
    db.session.commit()


def clear_coach_interactions(user_id: int) -> int:
    """Delete all CoachInteraction history for user_id and return removed count."""
    rows = list(
        db.session.scalars(
            select(CoachInteraction).where(CoachInteraction.user_id == user_id)
        ).all()
    )
    count = len(rows)
    for r in rows:
        db.session.delete(r)
    db.session.commit()
    return count
