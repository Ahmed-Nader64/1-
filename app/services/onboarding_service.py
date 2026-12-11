"""Onboarding workflow business logic."""

from __future__ import annotations

from sqlalchemy import select

from app.domain.constants import COMMON_CHALLENGE_LABELS, DEVELOPMENT_AREA_LABELS
from app.extensions import db
from app.models.base import utc_now
from app.models.onboarding import OnboardingProfile
from app.models.user import User


def get_or_create_profile(user_id: int) -> OnboardingProfile:
    """Return the user's OnboardingProfile, creating an empty one if absent."""
    profile = db.session.scalar(
        select(OnboardingProfile).where(OnboardingProfile.user_id == user_id)
    )
    if profile is None:
        profile = OnboardingProfile(
            user_id=user_id,
            development_areas=[],
            current_challenges=[],
            initial_priorities=[],
        )
        db.session.add(profile)
        db.session.commit()
    return profile


def save_development_areas(
    user_id: int,
    *,
    areas: list[str],
    custom_area: str | None = None,
) -> OnboardingProfile:
    """Persist selected development areas and optional custom area."""
    profile = get_or_create_profile(user_id)
    valid_areas = [slug for slug in areas if slug in DEVELOPMENT_AREA_LABELS]
    # Deduplicate while preserving order
    profile.development_areas = list(dict.fromkeys(valid_areas))
    cleaned_custom = (custom_area or "").strip()
    profile.custom_area = cleaned_custom[:120] if cleaned_custom else None
    db.session.commit()
    return profile


def save_challenges(
    user_id: int,
    *,
    challenges: list[str],
    challenge_notes: str | None = None,
) -> OnboardingProfile:
    """Persist identified current friction challenges and optional reflection notes."""
    profile = get_or_create_profile(user_id)
    valid_challenges = [slug for slug in challenges if slug in COMMON_CHALLENGE_LABELS]
    profile.current_challenges = list(dict.fromkeys(valid_challenges))
    cleaned_notes = (challenge_notes or "").strip()
    profile.challenge_notes = cleaned_notes or None
    db.session.commit()
    return profile


def save_priorities_and_complete(
    user: User,
    *,
    priorities: list[str],
) -> OnboardingProfile:
    """Persist initial priorities and mark the user's onboarding as completed."""
    profile = get_or_create_profile(user.id)
    cleaned_priorities = [p.strip()[:160] for p in priorities if p and p.strip()]
    profile.initial_priorities = cleaned_priorities[:5]
    if profile.completed_at is None:
        profile.completed_at = utc_now()
    user.onboarding_completed = True
    db.session.commit()
    return profile


def skip_onboarding(user: User) -> None:
    """Allow a user to enter the workspace immediately without forced setup."""
    get_or_create_profile(user.id)
    user.onboarding_completed = True
    db.session.commit()
