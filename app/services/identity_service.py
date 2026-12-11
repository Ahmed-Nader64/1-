"""Identity Management business logic: desired identities, linked habits, and mastery evidence."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import case, select

from app.domain.constants import (
    EVIDENCE_SOURCE_TYPES,
    HABIT_SCHEDULE_TYPES,
    IDENTITY_CATEGORY_LABELS,
    IDENTITY_STATUSES,
    VALID_IDENTITY_HEXES,
    format_schedule_summary,
)
from app.extensions import db
from app.models.habit import Habit, HabitRevision, HabitSchedule
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence


class IdentityServiceError(ValueError):
    """Raised when an identity, linked habit, or evidence operation violates domain rules."""


class IdentityNotFoundError(LookupError):
    """Raised when a requested identity, habit, or evidence item does not exist for the user."""


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def _normalize_color_hex(color_hex: str | None) -> str:
    if not color_hex:
        return "#1E40AF"
    candidate = color_hex.strip().upper()
    if candidate not in VALID_IDENTITY_HEXES:
        raise IdentityServiceError("Please select one of the provided accent colors.")
    return candidate


def _validate_category(category: str | None) -> str:
    slug = (category or "personal_growth").strip()
    if slug not in IDENTITY_CATEGORY_LABELS:
        raise IdentityServiceError("Please select a valid identity category.")
    return slug


def _validate_status(status: str | None) -> str:
    value = (status or "active").strip()
    if value not in IDENTITY_STATUSES:
        raise IdentityServiceError("Invalid identity status.")
    return value


def list_identities(
    user_id: int,
    *,
    view: str = "active",
    category: str | None = None,
) -> list[Identity]:
    """List a user's identities filtered by lifecycle view and optional category."""
    stmt = select(Identity).where(Identity.user_id == user_id)

    if view == "archived":
        stmt = stmt.where(Identity.status == "archived")
    elif view == "all":
        pass
    else:
        stmt = stmt.where(Identity.status.in_(("active", "evolving")))

    if category and category in IDENTITY_CATEGORY_LABELS:
        stmt = stmt.where(Identity.category == category)

    status_rank = case(
        (Identity.status == "active", 0),
        (Identity.status == "evolving", 1),
        else_=2,
    )
    stmt = stmt.order_by(status_rank, Identity.created_at.desc())
    return list(db.session.scalars(stmt).all())


def count_identities_by_view(user_id: int) -> dict[str, int]:
    """Return factual counts of active/evolving vs archived identities for navigation badges."""
    rows = db.session.scalars(
        select(Identity).where(Identity.user_id == user_id)
    ).all()
    active_count = sum(1 for item in rows if item.status in ("active", "evolving"))
    archived_count = sum(1 for item in rows if item.status == "archived")
    return {
        "active": active_count,
        "archived": archived_count,
        "total": len(rows),
    }


def get_identity_for_user(user_id: int, identity_id: int) -> Identity:
    """Fetch a single identity strictly scoped to user_id."""
    identity = db.session.scalar(
        select(Identity).where(Identity.id == identity_id, Identity.user_id == user_id)
    )
    if identity is None:
        raise IdentityNotFoundError("Identity not found.")
    return identity


def create_identity(
    user_id: int,
    *,
    name: str,
    description: str | None = None,
    why_it_matters: str | None = None,
    who_it_serves: str | None = None,
    category: str = "personal_growth",
    status: str = "active",
    supporting_behaviors: str | None = None,
    color_hex: str = "#1E40AF",
    statement: str | None = None,
) -> Identity:
    """Create a new desired identity for the user."""
    cleaned_name = (name or "").strip()
    if len(cleaned_name) < 3:
        raise IdentityServiceError("Identity title must be at least 3 characters.")

    resolved_status = _validate_status(status)
    resolved_category = _validate_category(category)
    resolved_color = _normalize_color_hex(color_hex)
    resolved_statement = (statement or "").strip() or cleaned_name

    identity = Identity(
        user_id=user_id,
        name=cleaned_name,
        statement=resolved_statement[:255],
        description=_clean_optional_text(description),
        why_it_matters=_clean_optional_text(why_it_matters),
        who_it_serves=_clean_optional_text(who_it_serves),
        category=resolved_category,
        status=resolved_status,
        supporting_behaviors=_clean_optional_text(supporting_behaviors),
        color_hex=resolved_color,
        is_active=(resolved_status != "archived"),
    )
    db.session.add(identity)
    db.session.commit()
    return identity


def update_identity(
    user_id: int,
    identity_id: int,
    *,
    name: str,
    description: str | None = None,
    why_it_matters: str | None = None,
    who_it_serves: str | None = None,
    category: str = "personal_growth",
    status: str = "active",
    supporting_behaviors: str | None = None,
    color_hex: str = "#1E40AF",
) -> Identity:
    """Update an existing identity so it can evolve as the user grows."""
    identity = get_identity_for_user(user_id, identity_id)

    cleaned_name = (name or "").strip()
    if len(cleaned_name) < 3:
        raise IdentityServiceError("Identity title must be at least 3 characters.")

    resolved_status = _validate_status(status)
    identity.name = cleaned_name
    identity.statement = cleaned_name[:255]
    identity.description = _clean_optional_text(description)
    identity.why_it_matters = _clean_optional_text(why_it_matters)
    identity.who_it_serves = _clean_optional_text(who_it_serves)
    identity.category = _validate_category(category)
    identity.status = resolved_status
    identity.is_active = resolved_status != "archived"
    identity.supporting_behaviors = _clean_optional_text(supporting_behaviors)
    identity.color_hex = _normalize_color_hex(color_hex)

    db.session.commit()
    return identity


def archive_identity(user_id: int, identity_id: int) -> Identity:
    """Archive an identity while preserving all linked evidence and history."""
    identity = get_identity_for_user(user_id, identity_id)
    identity.status = "archived"
    identity.is_active = False
    db.session.commit()
    return identity


def restore_identity(user_id: int, identity_id: int) -> Identity:
    """Restore an archived identity back to active status."""
    identity = get_identity_for_user(user_id, identity_id)
    identity.status = "active"
    identity.is_active = True
    db.session.commit()
    return identity


def list_linkable_habits(user_id: int, identity_id: int) -> list[Habit]:
    """Return user-owned active/paused habits not currently linked to this identity."""
    get_identity_for_user(user_id, identity_id)
    stmt = (
        select(Habit)
        .where(
            Habit.user_id == user_id,
            Habit.status.in_(("active", "paused")),
            (Habit.identity_id.is_(None)) | (Habit.identity_id != identity_id),
        )
        .order_by(Habit.title.asc())
    )
    return list(db.session.scalars(stmt).all())


def create_and_connect_habit(
    user_id: int,
    identity_id: int,
    *,
    title: str,
    minimum_version: str,
    schedule_type: str = "daily",
    cue_trigger: str | None = None,
    cue_location: str | None = None,
) -> Habit:
    """Create a supporting habit and connect it directly to the user's identity."""
    identity = get_identity_for_user(user_id, identity_id)

    cleaned_title = (title or "").strip()
    cleaned_floor = (minimum_version or "").strip()
    if len(cleaned_title) < 2:
        raise IdentityServiceError("Habit title must be at least 2 characters.")
    if len(cleaned_floor) < 2:
        raise IdentityServiceError("Please specify a 2-minute starter version for this habit.")

    schedule = (schedule_type or "daily").strip()
    if schedule not in HABIT_SCHEDULE_TYPES:
        raise IdentityServiceError("Invalid habit schedule type.")

    habit = Habit(
        user_id=user_id,
        identity_id=identity.id,
        title=cleaned_title,
        category=identity.category,
        minimum_version=cleaned_floor,
        schedule_type=schedule,
        cue_trigger=_clean_optional_text(cue_trigger),
        cue_location=_clean_optional_text(cue_location),
        status="active",
    )
    db.session.add(habit)
    db.session.flush()

    today = date.today()
    db.session.add(
        HabitSchedule(
            habit_id=habit.id,
            schedule_type=schedule,
            times_per_week=3 if schedule == "times_per_week" else None,
            weekdays_mask=127 if schedule == "specific_weekdays" else None,
            effective_from=today,
            change_note="Initial schedule",
        )
    )
    db.session.add(
        HabitRevision(
            habit_id=habit.id,
            user_id=user_id,
            effective_date=today,
            revision_type="created",
            minimum_version=cleaned_floor,
            difficulty="moderate",
            schedule_summary=format_schedule_summary(schedule),
            change_reason="Created from identity workspace",
        )
    )
    db.session.commit()
    return habit


def connect_existing_habit(user_id: int, identity_id: int, habit_id: int) -> Habit:
    """Connect an existing user-owned habit to the specified identity."""
    identity = get_identity_for_user(user_id, identity_id)
    habit = db.session.scalar(
        select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
    )
    if habit is None:
        raise IdentityNotFoundError("Habit not found.")

    habit.identity_id = identity.id
    db.session.commit()
    return habit


def disconnect_habit(user_id: int, identity_id: int, habit_id: int) -> Habit:
    """Detach a habit from an identity without deleting the habit or past evidence."""
    get_identity_for_user(user_id, identity_id)
    habit = db.session.scalar(
        select(Habit).where(
            Habit.id == habit_id,
            Habit.user_id == user_id,
            Habit.identity_id == identity_id,
        )
    )
    if habit is None:
        raise IdentityNotFoundError("Habit link not found.")

    habit.identity_id = None
    db.session.commit()
    return habit


def add_identity_evidence(
    user_id: int,
    identity_id: int,
    *,
    summary: str,
    evidence_date: date,
    habit_id: int | None = None,
    note: str | None = None,
    source_type: str = "manual",
) -> MasteryEvidence:
    """Record a concrete piece of behavioral evidence supporting an identity."""
    identity = get_identity_for_user(user_id, identity_id)

    cleaned_summary = (summary or "").strip()
    if len(cleaned_summary) < 3:
        raise IdentityServiceError("Evidence summary must be at least 3 characters.")

    if source_type not in EVIDENCE_SOURCE_TYPES:
        raise IdentityServiceError("Invalid evidence source type.")

    resolved_habit_id: int | None = None
    if habit_id:
        habit = db.session.scalar(
            select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
        )
        if habit is None:
            raise IdentityNotFoundError("Selected habit was not found.")
        resolved_habit_id = habit.id

    entry = MasteryEvidence(
        user_id=user_id,
        identity_id=identity.id,
        habit_id=resolved_habit_id,
        evidence_date=evidence_date,
        source_type=source_type,
        summary=cleaned_summary[:280],
        note=_clean_optional_text(note),
    )
    db.session.add(entry)
    db.session.commit()
    return entry


def delete_identity_evidence(user_id: int, identity_id: int, evidence_id: int) -> None:
    """Delete an evidence entry strictly scoped to user_id and identity_id."""
    get_identity_for_user(user_id, identity_id)
    entry = db.session.scalar(
        select(MasteryEvidence).where(
            MasteryEvidence.id == evidence_id,
            MasteryEvidence.identity_id == identity_id,
            MasteryEvidence.user_id == user_id,
        )
    )
    if entry is None:
        raise IdentityNotFoundError("Evidence entry not found.")

    db.session.delete(entry)
    db.session.commit()


def list_recent_evidence_for_user(user_id: int, *, limit: int = 5) -> list[MasteryEvidence]:
    """Return the most recent mastery evidence entries across all user identities."""
    stmt = (
        select(MasteryEvidence)
        .where(MasteryEvidence.user_id == user_id)
        .order_by(MasteryEvidence.evidence_date.desc(), MasteryEvidence.created_at.desc())
        .limit(limit)
    )
    return list(db.session.scalars(stmt).all())


def get_identity_summary_stats(identity: Identity, *, reference_date: date) -> dict[str, int]:
    """Return neutral factual counts for an identity (never a moral or character score)."""
    thirty_days_ago = reference_date - timedelta(days=29)
    active_habits = [h for h in identity.habits if h.status in ("active", "paused")]
    recent_evidence = [
        e for e in identity.evidence_entries if e.evidence_date >= thirty_days_ago
    ]
    return {
        "connected_habits_count": len(active_habits),
        "evidence_total": len(identity.evidence_entries),
        "evidence_last_30d": len(recent_evidence),
    }
