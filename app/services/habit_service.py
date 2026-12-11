"""Habit Management business logic: Atomic Habits design, schedules, revisions, stacking, and non-destructive history."""

from __future__ import annotations

from collections import deque
from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import case, select

from app.domain.constants import (
    HABIT_DIFFICULTY_LABELS,
    HABIT_LOG_STATUSES,
    HABIT_SCHEDULE_TYPES,
    HABIT_STATUSES,
    HABIT_TYPE_LABELS,
    IDENTITY_CATEGORY_LABELS,
    OBSTACLE_TAG_LABELS,
    format_schedule_summary,
)
from app.extensions import db
from app.models.base import utc_now
from app.models.habit import (
    Habit,
    HabitLog,
    HabitRevision,
    HabitSchedule,
    HabitStack,
)
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.utils.inputs import clean_text as _clean_text


class HabitServiceError(ValueError):
    """Raised when a habit operation violates domain or behavioral rules."""


class HabitNotFoundError(LookupError):
    """Raised when a habit, schedule, or stack edge does not exist for the user."""


def _validate_habit_type_and_target(
    habit_type: str,
    target_value: float | None,
    target_unit: str | None,
) -> tuple[str, float | None, str | None]:
    ht = (habit_type or "completion").strip()
    if ht not in HABIT_TYPE_LABELS:
        raise HabitServiceError("Please choose a valid habit type.")

    unit = _clean_text(target_unit)
    val = float(target_value) if target_value is not None else None

    if val is not None and val <= 0:
        raise HabitServiceError("Target value must be greater than zero.")

    if ht in ("duration", "quantity", "frequency") and val is None:
        raise HabitServiceError(
            f"{HABIT_TYPE_LABELS[ht]} habits require a numeric target greater than zero."
        )

    if val is not None and not unit:
        if ht == "duration":
            unit = "minutes"
        elif ht == "frequency":
            unit = "times"

    if ht == "completion" and val is None:
        unit = None

    return ht, val, unit


def _validate_schedule_params(
    *,
    schedule_type: str,
    weekdays_mask: int | None,
    times_per_week: int | None,
    interval_days: int | None,
) -> tuple[str, int | None, int | None, int | None]:
    st = (schedule_type or "daily").strip()
    if st not in HABIT_SCHEDULE_TYPES:
        raise HabitServiceError("Please select a valid schedule type.")

    if st == "specific_weekdays":
        if not weekdays_mask or weekdays_mask < 1 or weekdays_mask > 127:
            raise HabitServiceError("Select at least one weekday for a specific-weekdays schedule.")
        return st, int(weekdays_mask), None, None

    if st == "times_per_week":
        if times_per_week is None or not (1 <= int(times_per_week) <= 7):
            raise HabitServiceError("Weekly frequency target must be between 1 and 7 times per week.")
        return st, None, int(times_per_week), None

    if st == "interval_days":
        if interval_days is None or not (1 <= int(interval_days) <= 365):
            raise HabitServiceError("Repeat interval must be between 1 and 365 days.")
        return st, None, None, int(interval_days)

    return "daily", None, None, None


def _validate_identity_ownership(user_id: int, identity_id: int | None) -> int | None:
    if not identity_id:
        return None
    identity = db.session.scalar(
        select(Identity).where(Identity.id == identity_id, Identity.user_id == user_id)
    )
    if identity is None:
        raise HabitNotFoundError("Selected identity was not found.")
    return identity.id


def list_habits(
    user_id: int,
    *,
    view: str = "active",
    habit_type: str | None = None,
    identity_id: int | None = None,
    category: str | None = None,
) -> list[Habit]:
    """List user-owned habits filtered by status view, type, identity, or category."""
    stmt = select(Habit).where(Habit.user_id == user_id)

    if view == "paused":
        stmt = stmt.where(Habit.status == "paused")
    elif view == "graduated":
        stmt = stmt.where(Habit.status == "graduated")
    elif view == "archived":
        stmt = stmt.where(Habit.status == "archived")
    elif view == "all":
        pass
    else:
        stmt = stmt.where(Habit.status == "active")

    if habit_type and habit_type in HABIT_TYPE_LABELS:
        stmt = stmt.where(Habit.habit_type == habit_type)
    if identity_id:
        stmt = stmt.where(Habit.identity_id == identity_id)
    if category and category in IDENTITY_CATEGORY_LABELS:
        stmt = stmt.where(Habit.category == category)

    status_rank = case(
        (Habit.status == "active", 0),
        (Habit.status == "paused", 1),
        (Habit.status == "graduated", 2),
        else_=3,
    )
    stmt = stmt.order_by(status_rank, Habit.created_at.desc(), Habit.id.desc())
    return list(db.session.scalars(stmt).all())


def count_habits_by_status(user_id: int) -> dict[str, int]:
    """Return habit counts grouped by lifecycle status."""
    rows = db.session.scalars(select(Habit).where(Habit.user_id == user_id)).all()
    counts = {status: 0 for status in HABIT_STATUSES}
    for habit in rows:
        counts[habit.status] = counts.get(habit.status, 0) + 1
    counts["total"] = len(rows)
    return counts


def get_habit_for_user(user_id: int, habit_id: int) -> Habit:
    """Fetch a habit strictly scoped to user_id."""
    habit = db.session.scalar(
        select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
    )
    if habit is None:
        raise HabitNotFoundError("Habit not found.")
    return habit


def create_habit(
    user_id: int,
    *,
    title: str,
    minimum_version: str,
    description: str | None = None,
    category: str = "personal_growth",
    identity_id: int | None = None,
    habit_type: str = "completion",
    start_date: date | None = None,
    target_value: float | None = None,
    target_unit: str | None = None,
    difficulty: str = "moderate",
    schedule_type: str = "daily",
    weekdays_mask: int | None = None,
    times_per_week: int | None = None,
    interval_days: int | None = None,
    preferred_time: time | None = None,
    reminder_enabled: bool = False,
    reminder_time: time | None = None,
    cue_trigger: str | None = None,
    cue_location: str | None = None,
    routine_steps: str | None = None,
    motivation_note: str | None = None,
    environment_setup: str | None = None,
    reward_note: str | None = None,
    bad_habit_trigger: str | None = None,
    environment_change: str | None = None,
    friction_plan: str | None = None,
    alternative_behavior: str | None = None,
    status: str = "active",
    stack_after_habit_id: int | None = None,
    transition_cue: str | None = None,
) -> Habit:
    """Create a habit along with its initial schedule, revision entry, and optional stack link."""
    cleaned_title = (title or "").strip()
    cleaned_min = (minimum_version or "").strip()
    if len(cleaned_title) < 2:
        raise HabitServiceError("Habit name must be at least 2 characters.")
    if len(cleaned_min) < 2:
        raise HabitServiceError("Please provide a 2-minute minimum version so the habit stays easy to start.")

    if category not in IDENTITY_CATEGORY_LABELS:
        raise HabitServiceError("Please select a valid category.")
    if difficulty not in HABIT_DIFFICULTY_LABELS:
        raise HabitServiceError("Please select a valid difficulty level.")
    if status not in HABIT_STATUSES:
        raise HabitServiceError("Please select a valid habit status.")

    resolved_identity_id = _validate_identity_ownership(user_id, identity_id)
    resolved_type, resolved_val, resolved_unit = _validate_habit_type_and_target(
        habit_type,
        target_value,
        target_unit,
    )
    resolved_sched_type, resolved_mask, resolved_tpw, resolved_interval = _validate_schedule_params(
        schedule_type=schedule_type,
        weekdays_mask=weekdays_mask,
        times_per_week=times_per_week,
        interval_days=interval_days,
    )

    effective_start = start_date or date.today()
    anchor_habit: Habit | None = None
    if stack_after_habit_id:
        anchor_habit = get_habit_for_user(user_id, stack_after_habit_id)

    habit = Habit(
        user_id=user_id,
        identity_id=resolved_identity_id,
        title=cleaned_title,
        description=_clean_text(description),
        category=category,
        habit_type=resolved_type,
        start_date=effective_start,
        target_value=resolved_val,
        target_unit=resolved_unit,
        minimum_version=cleaned_min,
        difficulty=difficulty,
        schedule_type=resolved_sched_type,
        cue_trigger=_clean_text(cue_trigger),
        cue_location=_clean_text(cue_location),
        routine_steps=_clean_text(routine_steps),
        motivation_note=_clean_text(motivation_note),
        environment_setup=_clean_text(environment_setup),
        reward_note=_clean_text(reward_note),
        bad_habit_trigger=_clean_text(bad_habit_trigger),
        environment_change=_clean_text(environment_change),
        friction_plan=_clean_text(friction_plan),
        alternative_behavior=_clean_text(alternative_behavior),
        status=status,
    )
    db.session.add(habit)
    db.session.flush()

    schedule = HabitSchedule(
        habit_id=habit.id,
        schedule_type=resolved_sched_type,
        weekdays_mask=resolved_mask,
        times_per_week=resolved_tpw,
        interval_days=resolved_interval,
        preferred_time=preferred_time,
        reminder_enabled=bool(reminder_enabled and reminder_time is not None) or bool(reminder_enabled),
        reminder_time=reminder_time if reminder_enabled else None,
        effective_from=effective_start,
        effective_to=None,
        change_note="Initial schedule",
    )
    db.session.add(schedule)

    revision = HabitRevision(
        habit_id=habit.id,
        user_id=user_id,
        effective_date=effective_start,
        revision_type="created",
        target_value=resolved_val,
        target_unit=resolved_unit,
        minimum_version=cleaned_min,
        difficulty=difficulty,
        schedule_summary=format_schedule_summary(
            resolved_sched_type,
            weekdays_mask=resolved_mask,
            times_per_week=resolved_tpw,
            interval_days=resolved_interval,
            preferred_time=preferred_time,
        ),
        change_reason="Habit created",
    )
    db.session.add(revision)

    if anchor_habit is not None:
        stack = HabitStack(
            user_id=user_id,
            anchor_habit_id=anchor_habit.id,
            stacked_habit_id=habit.id,
            transition_cue=_clean_text(transition_cue),
        )
        db.session.add(stack)

    db.session.commit()
    return habit


def update_habit(
    user_id: int,
    habit_id: int,
    *,
    title: str,
    minimum_version: str,
    description: str | None = None,
    category: str = "personal_growth",
    identity_id: int | None = None,
    habit_type: str = "completion",
    start_date: date | None = None,
    target_value: float | None = None,
    target_unit: str | None = None,
    difficulty: str = "moderate",
    cue_trigger: str | None = None,
    cue_location: str | None = None,
    routine_steps: str | None = None,
    motivation_note: str | None = None,
    environment_setup: str | None = None,
    reward_note: str | None = None,
    bad_habit_trigger: str | None = None,
    environment_change: str | None = None,
    friction_plan: str | None = None,
    alternative_behavior: str | None = None,
    status: str = "active",
    reference_date: date | None = None,
) -> Habit:
    """Update a habit's design without altering any historical HabitLog records."""
    habit = get_habit_for_user(user_id, habit_id)

    cleaned_title = (title or "").strip()
    cleaned_min = (minimum_version or "").strip()
    if len(cleaned_title) < 2:
        raise HabitServiceError("Habit name must be at least 2 characters.")
    if len(cleaned_min) < 2:
        raise HabitServiceError("Please provide a 2-minute minimum version.")
    if category not in IDENTITY_CATEGORY_LABELS:
        raise HabitServiceError("Please select a valid category.")
    if difficulty not in HABIT_DIFFICULTY_LABELS:
        raise HabitServiceError("Please select a valid difficulty level.")
    if status not in HABIT_STATUSES:
        raise HabitServiceError("Please select a valid habit status.")

    resolved_identity_id = _validate_identity_ownership(user_id, identity_id)
    resolved_type, resolved_val, resolved_unit = _validate_habit_type_and_target(
        habit_type,
        target_value,
        target_unit,
    )

    target_or_min_changed = (
        habit.target_value != resolved_val
        or habit.target_unit != resolved_unit
        or habit.minimum_version != cleaned_min
        or habit.difficulty != difficulty
    )
    status_changed = habit.status != status

    habit.title = cleaned_title
    habit.description = _clean_text(description)
    habit.category = category
    habit.identity_id = resolved_identity_id
    habit.habit_type = resolved_type
    if start_date is not None:
        habit.start_date = start_date
    habit.target_value = resolved_val
    habit.target_unit = resolved_unit
    habit.minimum_version = cleaned_min
    habit.difficulty = difficulty
    habit.cue_trigger = _clean_text(cue_trigger)
    habit.cue_location = _clean_text(cue_location)
    habit.routine_steps = _clean_text(routine_steps)
    habit.motivation_note = _clean_text(motivation_note)
    habit.environment_setup = _clean_text(environment_setup)
    habit.reward_note = _clean_text(reward_note)
    habit.bad_habit_trigger = _clean_text(bad_habit_trigger)
    habit.environment_change = _clean_text(environment_change)
    habit.friction_plan = _clean_text(friction_plan)
    habit.alternative_behavior = _clean_text(alternative_behavior)
    habit.status = status

    if target_or_min_changed or status_changed:
        rev_type = "target_change" if target_or_min_changed else "status_change"
        db.session.add(
            HabitRevision(
                habit_id=habit.id,
                user_id=user_id,
                effective_date=reference_date or date.today(),
                revision_type=rev_type,
                target_value=resolved_val,
                target_unit=resolved_unit,
                minimum_version=cleaned_min,
                difficulty=difficulty,
                schedule_summary=habit.schedule_summary,
                change_reason=f"Updated via habit editor ({rev_type.replace('_', ' ')})",
            )
        )

    db.session.commit()
    return habit


def change_habit_status(
    user_id: int,
    habit_id: int,
    *,
    new_status: str,
    reason: str | None = None,
    reference_date: date | None = None,
) -> Habit:
    """Pause, activate, graduate, or archive a habit without deleting historical logs."""
    habit = get_habit_for_user(user_id, habit_id)
    if new_status not in HABIT_STATUSES:
        raise HabitServiceError("Invalid habit status.")

    if habit.status != new_status:
        habit.status = new_status
        db.session.add(
            HabitRevision(
                habit_id=habit.id,
                user_id=user_id,
                effective_date=reference_date or date.today(),
                revision_type="status_change",
                target_value=habit.target_value,
                target_unit=habit.target_unit,
                minimum_version=habit.minimum_version,
                difficulty=habit.difficulty,
                schedule_summary=habit.schedule_summary,
                change_reason=_clean_text(reason) or f"Status changed to {new_status}",
            )
        )
        db.session.commit()
    return habit


def reschedule_habit(
    user_id: int,
    habit_id: int,
    *,
    schedule_type: str,
    weekdays_mask: int | None = None,
    times_per_week: int | None = None,
    interval_days: int | None = None,
    preferred_time: time | None = None,
    reminder_enabled: bool = False,
    reminder_time: time | None = None,
    effective_from: date | None = None,
    change_note: str | None = None,
) -> HabitSchedule:
    """Create a new effective-dated schedule while preserving prior schedule history and logs."""
    habit = get_habit_for_user(user_id, habit_id)
    resolved_type, resolved_mask, resolved_tpw, resolved_interval = _validate_schedule_params(
        schedule_type=schedule_type,
        weekdays_mask=weekdays_mask,
        times_per_week=times_per_week,
        interval_days=interval_days,
    )

    start_from = effective_from or date.today()
    current_active = habit.active_schedule
    if current_active is not None and current_active.effective_to is None:
        if start_from > current_active.effective_from:
            current_active.effective_to = start_from - timedelta(days=1)
        else:
            current_active.effective_to = current_active.effective_from

    new_schedule = HabitSchedule(
        habit_id=habit.id,
        schedule_type=resolved_type,
        weekdays_mask=resolved_mask,
        times_per_week=resolved_tpw,
        interval_days=resolved_interval,
        preferred_time=preferred_time,
        reminder_enabled=bool(reminder_enabled),
        reminder_time=reminder_time if reminder_enabled else None,
        effective_from=start_from,
        effective_to=None,
        change_note=_clean_text(change_note),
    )
    habit.schedule_type = resolved_type
    db.session.add(new_schedule)

    db.session.add(
        HabitRevision(
            habit_id=habit.id,
            user_id=user_id,
            effective_date=start_from,
            revision_type="reschedule",
            target_value=habit.target_value,
            target_unit=habit.target_unit,
            minimum_version=habit.minimum_version,
            difficulty=habit.difficulty,
            schedule_summary=new_schedule.summary,
            change_reason=_clean_text(change_note) or "Schedule updated",
        )
    )
    db.session.commit()
    return new_schedule


def change_habit_target(
    user_id: int,
    habit_id: int,
    *,
    target_value: float | None,
    target_unit: str | None,
    minimum_version: str,
    difficulty: str,
    effective_date: date | None = None,
    change_reason: str | None = None,
) -> HabitRevision:
    """Update a habit's target/minimum/difficulty non-destructively and record a revision."""
    habit = get_habit_for_user(user_id, habit_id)
    cleaned_min = (minimum_version or "").strip()
    if len(cleaned_min) < 2:
        raise HabitServiceError("Minimum version must be at least 2 characters.")
    if difficulty not in HABIT_DIFFICULTY_LABELS:
        raise HabitServiceError("Please select a valid difficulty.")

    _, resolved_val, resolved_unit = _validate_habit_type_and_target(
        habit.habit_type,
        target_value,
        target_unit,
    )

    habit.target_value = resolved_val
    habit.target_unit = resolved_unit
    habit.minimum_version = cleaned_min
    habit.difficulty = difficulty

    revision = HabitRevision(
        habit_id=habit.id,
        user_id=user_id,
        effective_date=effective_date or date.today(),
        revision_type="target_change",
        target_value=resolved_val,
        target_unit=resolved_unit,
        minimum_version=cleaned_min,
        difficulty=difficulty,
        schedule_summary=habit.schedule_summary,
        change_reason=_clean_text(change_reason) or "Target adjusted",
    )
    db.session.add(revision)
    db.session.commit()
    return revision


def _would_create_stack_cycle(user_id: int, anchor_id: int, stacked_id: int) -> bool:
    """Return True if adding anchor_id -> stacked_id would form a cycle."""
    if anchor_id == stacked_id:
        return True
    edges = db.session.scalars(
        select(HabitStack).where(HabitStack.user_id == user_id)
    ).all()
    adjacency: dict[int, list[int]] = {}
    for edge in edges:
        adjacency.setdefault(edge.anchor_habit_id, []).append(edge.stacked_habit_id)

    visited: set[int] = set()
    queue: deque[int] = deque([stacked_id])
    while queue:
        current = queue.popleft()
        if current == anchor_id:
            return True
        if current in visited:
            continue
        visited.add(current)
        for nxt in adjacency.get(current, []):
            queue.append(nxt)
    return False


def add_habit_stack(
    user_id: int,
    *,
    anchor_habit_id: int,
    stacked_habit_id: int,
    transition_cue: str | None = None,
) -> HabitStack:
    """Connect two user-owned habits in a directed habit stack (anchor -> stacked)."""
    anchor = get_habit_for_user(user_id, anchor_habit_id)
    stacked = get_habit_for_user(user_id, stacked_habit_id)

    if anchor.id == stacked.id:
        raise HabitServiceError("A habit cannot be stacked onto itself.")

    existing = db.session.scalar(
        select(HabitStack).where(
            HabitStack.user_id == user_id,
            HabitStack.anchor_habit_id == anchor.id,
            HabitStack.stacked_habit_id == stacked.id,
        )
    )
    if existing is not None:
        raise HabitServiceError("These two habits are already connected in that order.")

    if _would_create_stack_cycle(user_id, anchor.id, stacked.id):
        raise HabitServiceError(
            "Connecting these habits would create a circular habit stack loop."
        )

    stack = HabitStack(
        user_id=user_id,
        anchor_habit_id=anchor.id,
        stacked_habit_id=stacked.id,
        transition_cue=_clean_text(transition_cue),
    )
    db.session.add(stack)
    db.session.commit()
    return stack


def remove_habit_stack(user_id: int, stack_id: int) -> None:
    """Remove a habit stack link owned by user_id without deleting either habit."""
    stack = db.session.scalar(
        select(HabitStack).where(HabitStack.id == stack_id, HabitStack.user_id == user_id)
    )
    if stack is None:
        raise HabitNotFoundError("Habit stack link not found.")
    db.session.delete(stack)
    db.session.commit()


def list_habit_stacks(user_id: int) -> list[HabitStack]:
    """Return all habit stack links for a user."""
    stmt = (
        select(HabitStack)
        .where(HabitStack.user_id == user_id)
        .order_by(HabitStack.id.asc())
    )
    return list(db.session.scalars(stmt).all())


def get_habit_stack_chains(user_id: int) -> list[list[dict]]:
    """Build readable sequential chains from root anchor habits to downstream stacked habits."""
    stacks = list_habit_stacks(user_id)
    if not stacks:
        return []

    outgoing: dict[int, list[HabitStack]] = {}
    incoming_ids: set[int] = set()
    habits_by_id: dict[int, Habit] = {}

    for edge in stacks:
        outgoing.setdefault(edge.anchor_habit_id, []).append(edge)
        incoming_ids.add(edge.stacked_habit_id)
        habits_by_id[edge.anchor_habit_id] = edge.anchor_habit
        habits_by_id[edge.stacked_habit_id] = edge.stacked_habit

    roots = [hid for hid in outgoing if hid not in incoming_ids]
    if not roots:
        roots = list(outgoing.keys())

    chains: list[list[dict]] = []

    def _walk(habit_id: int, path: list[dict], seen: set[int]) -> None:
        edges = outgoing.get(habit_id, [])
        if not edges:
            chains.append(path)
            return
        for edge in edges:
            if edge.stacked_habit_id in seen:
                chains.append(path)
                continue
            next_node = {
                "habit": edge.stacked_habit,
                "transition_cue": edge.transition_cue,
                "stack_id": edge.id,
            }
            _walk(edge.stacked_habit_id, [*path, next_node], seen | {edge.stacked_habit_id})

    for root_id in roots:
        root_habit = habits_by_id[root_id]
        _walk(
            root_id,
            [{"habit": root_habit, "transition_cue": root_habit.cue_trigger, "stack_id": None}],
            {root_id},
        )

    return chains


def record_habit_practice(
    user_id: int,
    habit_id: int,
    *,
    log_date: date,
    status: str,
    achieved_value: float | None = None,
    experienced_difficulty: int | None = None,
    obstacle_tag: str | None = None,
    note: str | None = None,
    add_to_evidence: bool = False,
    completed_at: datetime | None = None,
) -> HabitLog:
    """Record or update a habit practice entry while snapshotting the habit's current target."""
    habit = get_habit_for_user(user_id, habit_id)
    resolved_status = (status or "").strip()

    resolved_achieved: float | None = None
    if achieved_value is not None:
        if float(achieved_value) < 0:
            raise HabitServiceError("Logged value cannot be negative.")
        resolved_achieved = float(achieved_value)

    if resolved_status == "auto":
        if habit.target_value is not None and resolved_achieved is not None:
            if resolved_achieved >= habit.target_value:
                resolved_status = "completed"
            elif resolved_achieved > 0:
                resolved_status = "partially_completed"
            else:
                resolved_status = "in_progress"
        elif resolved_achieved is not None and resolved_achieved > 0:
            resolved_status = "completed"
        else:
            resolved_status = "in_progress"

    if resolved_status not in HABIT_LOG_STATUSES:
        raise HabitServiceError("Invalid practice log status.")

    if experienced_difficulty is not None:
        diff_int = int(experienced_difficulty)
        if not (1 <= diff_int <= 5):
            raise HabitServiceError("Experienced difficulty must be between 1 and 5.")
    else:
        diff_int = None

    cleaned_obstacle = _clean_text(obstacle_tag)
    if cleaned_obstacle and cleaned_obstacle not in OBSTACLE_TAG_LABELS:
        raise HabitServiceError("Invalid obstacle tag.")

    if resolved_status in ("completed", "minimum_version", "partially_completed", "in_progress"):
        if completed_at is not None:
            resolved_completed_at = (
                completed_at
                if completed_at.tzinfo is not None
                else completed_at.replace(tzinfo=timezone.utc)
            )
        else:
            resolved_completed_at = utc_now()
    else:
        resolved_completed_at = None

    existing = db.session.scalar(
        select(HabitLog).where(
            HabitLog.habit_id == habit.id,
            HabitLog.log_date == log_date,
        )
    )
    if existing is not None:
        existing.status = resolved_status
        existing.achieved_value = resolved_achieved
        existing.completed_at = resolved_completed_at
        existing.experienced_difficulty = diff_int
        existing.obstacle_tag = cleaned_obstacle
        existing.note = _clean_text(note)
        entry = existing
    else:
        entry = HabitLog(
            user_id=user_id,
            habit_id=habit.id,
            log_date=log_date,
            status=resolved_status,
            achieved_value=resolved_achieved,
            completed_at=resolved_completed_at,
            experienced_difficulty=diff_int,
            habit_type_snapshot=habit.habit_type,
            target_snapshot_value=habit.target_value,
            target_snapshot_unit=habit.target_unit,
            minimum_version_snapshot=habit.minimum_version,
            obstacle_tag=cleaned_obstacle,
            note=_clean_text(note),
        )
        db.session.add(entry)

    if add_to_evidence and habit.identity_id and resolved_status in ("completed", "minimum_version"):
        if resolved_status == "minimum_version":
            ev_summary = f"{habit.title} (2-min version: {habit.minimum_version})"
        elif resolved_achieved is not None and habit.target_unit:
            num = str(int(resolved_achieved)) if resolved_achieved.is_integer() else f"{resolved_achieved:g}"
            ev_summary = f"{habit.title}: {num} {habit.target_unit}"
        else:
            ev_summary = f"Practiced: {habit.title}"
        db.session.add(
            MasteryEvidence(
                user_id=user_id,
                identity_id=habit.identity_id,
                habit_id=habit.id,
                evidence_date=log_date,
                source_type="habit",
                summary=ev_summary[:280],
                note=_clean_text(note),
            )
        )

    db.session.commit()
    return entry


def get_habit_history_stats(habit: Habit, *, reference_date: date) -> dict[str, int]:
    """Return neutral completion-history indicators without character scoring."""
    thirty_days_ago = reference_date - timedelta(days=29)
    completed = sum(1 for item in habit.logs if item.status == "completed")
    minimum_wins = sum(1 for item in habit.logs if item.status == "minimum_version")
    recent_show_ups = sum(
        1
        for item in habit.logs
        if item.log_date >= thirty_days_ago and item.status in ("completed", "minimum_version")
    )
    return {
        "total_logged": len(habit.logs),
        "completed_count": completed,
        "minimum_count": minimum_wins,
        "last_30d_show_ups": recent_show_ups,
    }
