"""Authentication and user account business logic."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.user import User
from app.services.timezone_service import is_valid_timezone


class AuthServiceError(ValueError):
    """Domain error raised for invalid auth or profile operations."""


def register_user(
    *,
    email: str,
    display_name: str,
    password: str,
    timezone_name: str = "UTC",
) -> User:
    """Create and persist a new user account with a hashed password."""
    normalized_email = email.strip().lower()
    cleaned_name = display_name.strip()
    tz = timezone_name.strip() if is_valid_timezone(timezone_name) else "UTC"

    existing = db.session.scalar(
        select(User).where(User.email == normalized_email)
    )
    if existing is not None:
        raise AuthServiceError("An account with this email already exists.")

    user = User(
        email=normalized_email,
        display_name=cleaned_name,
        timezone=tz,
    )
    user.set_password(password)

    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError as exc:
        db.session.rollback()
        raise AuthServiceError("An account with this email already exists.") from exc

    return user


def authenticate_user(*, email: str, password: str) -> User | None:
    """Verify credentials and return the active User, or None if invalid."""
    normalized_email = email.strip().lower()
    user = db.session.scalar(select(User).where(User.email == normalized_email))
    if user is None or not user.is_active:
        return None
    if not user.check_password(password):
        return None
    return user


def update_user_preferences(
    user: User,
    *,
    display_name: str,
    timezone_name: str,
    weekly_review_day: int,
    default_focus_minutes: int,
) -> User:
    """Update a user's behavioral system preferences safely."""
    if not is_valid_timezone(timezone_name):
        raise AuthServiceError("Please provide a valid IANA timezone (e.g., UTC or America/New_York).")
    if not 0 <= weekly_review_day <= 6:
        raise AuthServiceError("Weekly review day must be between Sunday (0) and Saturday (6).")
    if not 5 <= default_focus_minutes <= 180:
        raise AuthServiceError("Default focus duration must be between 5 and 180 minutes.")

    user.display_name = display_name.strip()
    user.timezone = timezone_name.strip()
    user.weekly_review_day = weekly_review_day
    user.default_focus_minutes = default_focus_minutes
    db.session.commit()
    return user


def change_user_password(
    user: User,
    *,
    current_password: str,
    new_password: str,
) -> None:
    """Verify the current password and update the user's password hash."""
    if not user.check_password(current_password):
        raise AuthServiceError("Your current password is incorrect.")
    if len(new_password) < 10:
        raise AuthServiceError("New password must be at least 10 characters long.")
    if user.check_password(new_password):
        raise AuthServiceError("Please choose a new password different from your current one.")

    user.set_password(new_password)
    db.session.commit()
