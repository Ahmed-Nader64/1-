"""Focus Session service supporting live timer state, interruptions, and manual logging."""

from __future__ import annotations

import json
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.domain.constants import (
    FOCUS_SESSION_TYPES,
    FOCUS_SESSION_TYPE_LABELS,
    FOCUS_WORK_TYPES,
    OBSTACLE_TAG_LABELS,
)
from app.extensions import db
from app.models.base import utc_now
from app.models.focus_session import FocusSession
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.task import DailyTask
from app.services.habit_service import HabitNotFoundError, HabitServiceError, record_habit_practice
from app.utils.inputs import clean_text as _clean_text, ensure_utc as _ensure_utc

DEFAULT_PLANNED_MINUTES: dict[str, int] = {
    "pomodoro": 25,
    "short_break": 5,
    "long_break": 15,
    "custom": 45,
}


class FocusServiceError(ValueError):
    """Raised when a focus session payload violates domain constraints."""


class FocusNotFoundError(LookupError):
    """Raised when a focus session or linked entity does not exist for the user."""


class FocusConflictError(RuntimeError):
    """Raised when starting a live session while another session is already active."""


def _resolve_owned_links(
    user_id: int,
    *,
    identity_id: int | None = None,
    habit_id: int | None = None,
    goal_id: int | None = None,
    task_id: int | None = None,
) -> tuple[int | None, int | None, int | None, int | None]:
    res_identity = None
    if identity_id:
        row = db.session.scalar(
            select(Identity).where(Identity.id == int(identity_id), Identity.user_id == user_id)
        )
        if row is None:
            raise FocusNotFoundError("Selected identity was not found.")
        res_identity = row.id

    res_habit = None
    if habit_id:
        row = db.session.scalar(
            select(Habit).where(Habit.id == int(habit_id), Habit.user_id == user_id)
        )
        if row is None:
            raise FocusNotFoundError("Selected habit was not found.")
        res_habit = row.id

    res_goal = None
    if goal_id:
        row = db.session.scalar(
            select(Goal).where(Goal.id == int(goal_id), Goal.user_id == user_id)
        )
        if row is None:
            raise FocusNotFoundError("Selected goal was not found.")
        res_goal = row.id

    res_task = None
    if task_id:
        row = db.session.scalar(
            select(DailyTask).where(DailyTask.id == int(task_id), DailyTask.user_id == user_id)
        )
        if row is None:
            raise FocusNotFoundError("Selected task was not found.")
        res_task = row.id

    return res_identity, res_habit, res_goal, res_task


def get_active_focus_session(user_id: int) -> FocusSession | None:
    """Return the user's currently running focus session, if any."""
    stmt = (
        select(FocusSession)
        .where(FocusSession.user_id == user_id, FocusSession.status == "in_progress")
        .order_by(FocusSession.started_at.desc(), FocusSession.id.desc())
    )
    return db.session.scalar(stmt)


def get_focus_session_for_user(user_id: int, session_id: int) -> FocusSession:
    """Return a single focus session owned by the user or raise FocusNotFoundError."""
    session = db.session.scalar(
        select(FocusSession).where(FocusSession.id == session_id, FocusSession.user_id == user_id)
    )
    if session is None:
        raise FocusNotFoundError("Focus session was not found.")
    return session


def start_focus_session(
    user_id: int,
    *,
    session_date: date,
    session_type: str = "pomodoro",
    planned_minutes: int | None = None,
    intention_note: str | None = None,
    identity_id: int | None = None,
    habit_id: int | None = None,
    goal_id: int | None = None,
    task_id: int | None = None,
    now_utc: datetime | None = None,
) -> FocusSession:
    """Start a new live server-backed focus session if no other session is running."""
    if get_active_focus_session(user_id) is not None:
        raise FocusConflictError(
            "An active focus session is already in progress. Finish or stop it before starting another."
        )

    cleaned_type = (session_type or "pomodoro").strip()
    if cleaned_type not in FOCUS_SESSION_TYPES:
        raise FocusServiceError("Invalid focus session type.")

    resolved_planned = (
        int(planned_minutes)
        if planned_minutes is not None
        else DEFAULT_PLANNED_MINUTES.get(cleaned_type, 25)
    )
    if not (1 <= resolved_planned <= 240):
        raise FocusServiceError("Planned duration must be between 1 and 240 minutes.")

    res_identity, res_habit, res_goal, res_task = _resolve_owned_links(
        user_id,
        identity_id=identity_id,
        habit_id=habit_id,
        goal_id=goal_id,
        task_id=task_id,
    )

    start_ts = _ensure_utc(now_utc or utc_now())
    session = FocusSession(
        user_id=user_id,
        identity_id=res_identity,
        habit_id=res_habit,
        goal_id=res_goal,
        task_id=res_task,
        session_type=cleaned_type,
        session_date=session_date,
        intention_note=_clean_text(intention_note),
        planned_minutes=resolved_planned,
        actual_minutes=0,
        started_at=start_ts,
        ended_at=None,
        status="in_progress",
        interruption_count=0,
        interruption_notes=None,
    )
    db.session.add(session)
    db.session.commit()
    return session


def record_focus_interruption(
    user_id: int,
    session_id: int,
    *,
    note: str | None = None,
    now_utc: datetime | None = None,
) -> FocusSession:
    """Increment interruption count and append a timestamped distraction note to an active session."""
    session = get_focus_session_for_user(user_id, session_id)
    if session.status != "in_progress":
        raise FocusServiceError("Interruptions can only be logged on an active focus session.")

    ts = _ensure_utc(now_utc or utc_now())
    items = list(session.interruption_list)
    items.append({"at": ts.isoformat(), "note": _clean_text(note) or "Brief distraction"})

    session.interruption_count = int(session.interruption_count or 0) + 1
    session.interruption_notes = json.dumps(items)
    db.session.commit()
    return session


def finish_focus_session(
    user_id: int,
    session_id: int,
    *,
    status: str = "completed",
    actual_minutes: int | None = None,
    obstacle_tag: str | None = None,
    outcome_note: str | None = None,
    mark_task_done: bool = False,
    mark_habit_done: bool = False,
    local_today_date: date | None = None,
    now_utc: datetime | None = None,
) -> FocusSession:
    """Finalize an active focus session and optionally complete its linked task or habit."""
    resolved_status = (status or "completed").strip()
    if resolved_status not in ("completed", "interrupted", "aborted"):
        raise FocusServiceError("Invalid final focus session status.")

    session = get_focus_session_for_user(user_id, session_id)
    if session.status != "in_progress":
        raise FocusServiceError("This focus session has already ended.")

    cleaned_obstacle = _clean_text(obstacle_tag)
    if cleaned_obstacle and cleaned_obstacle not in OBSTACLE_TAG_LABELS:
        raise FocusServiceError("Invalid obstacle tag.")

    end_ts = _ensure_utc(now_utc or utc_now())
    start_ts = _ensure_utc(session.started_at)

    if actual_minutes is not None:
        resolved_actual = int(actual_minutes)
    else:
        elapsed_seconds = max(0.0, (end_ts - start_ts).total_seconds())
        resolved_actual = round(elapsed_seconds / 60.0)
        if resolved_status == "aborted" and elapsed_seconds < 30:
            resolved_actual = 0

    if not (0 <= resolved_actual <= 480):
        raise FocusServiceError("Actual focus minutes must be between 0 and 480.")

    cleaned_outcome = _clean_text(outcome_note)
    session.ended_at = end_ts
    session.status = resolved_status
    session.actual_minutes = resolved_actual
    session.obstacle_tag = cleaned_obstacle
    session.outcome_note = cleaned_outcome
    db.session.commit()

    if session.session_type in FOCUS_WORK_TYPES and resolved_status in ("completed", "interrupted"):
        if mark_task_done and session.task_id:
            task = db.session.scalar(
                select(DailyTask).where(DailyTask.id == session.task_id, DailyTask.user_id == user_id)
            )
            if task is not None and task.status != "completed":
                task.status = "completed"
                task.completed_at = end_ts
                db.session.commit()

        if mark_habit_done and session.habit_id:
            habit = db.session.scalar(
                select(Habit).where(Habit.id == session.habit_id, Habit.user_id == user_id)
            )
            if habit is not None:
                achieved = float(resolved_actual) if habit.habit_type == "duration" else None
                practice_note = cleaned_outcome or f"Completed via {resolved_actual}m focus session"
                try:
                    record_habit_practice(
                        user_id,
                        habit.id,
                        log_date=local_today_date or session.session_date,
                        status="completed",
                        achieved_value=achieved,
                        note=practice_note,
                        completed_at=end_ts,
                    )
                except (HabitNotFoundError, HabitServiceError):
                    pass

    return session


def log_focus_session(
    user_id: int,
    *,
    session_date: date,
    planned_minutes: int,
    actual_minutes: int,
    status: str = "completed",
    session_type: str = "pomodoro",
    interruption_count: int = 0,
    intention_note: str | None = None,
    obstacle_tag: str | None = None,
    outcome_note: str | None = None,
    identity_id: int | None = None,
    habit_id: int | None = None,
    goal_id: int | None = None,
    task_id: int | None = None,
    started_at: datetime | None = None,
) -> FocusSession:
    """Create and persist a completed/interrupted/aborted focus session directly."""
    cleaned_type = (session_type or "pomodoro").strip()
    if cleaned_type not in FOCUS_SESSION_TYPES:
        raise FocusServiceError("Invalid focus session type.")
    if not (1 <= int(planned_minutes) <= 240):
        raise FocusServiceError("Planned duration must be between 1 and 240 minutes.")
    if int(actual_minutes) < 0 or int(actual_minutes) > 480:
        raise FocusServiceError("Actual focus minutes must be between 0 and 480.")
    if int(interruption_count) < 0:
        raise FocusServiceError("Interruption count cannot be negative.")
    if status not in ("completed", "interrupted", "aborted"):
        raise FocusServiceError("Invalid focus session status.")

    cleaned_obstacle = _clean_text(obstacle_tag)
    if cleaned_obstacle and cleaned_obstacle not in OBSTACLE_TAG_LABELS:
        raise FocusServiceError("Invalid obstacle tag.")

    res_identity, res_habit, res_goal, res_task = _resolve_owned_links(
        user_id,
        identity_id=identity_id,
        habit_id=habit_id,
        goal_id=goal_id,
        task_id=task_id,
    )

    end_ts = _ensure_utc(utc_now())
    start_ts = _ensure_utc(started_at or end_ts)

    session = FocusSession(
        user_id=user_id,
        identity_id=res_identity,
        habit_id=res_habit,
        goal_id=res_goal,
        task_id=res_task,
        session_type=cleaned_type,
        session_date=session_date,
        intention_note=_clean_text(intention_note),
        planned_minutes=int(planned_minutes),
        actual_minutes=int(actual_minutes),
        started_at=start_ts,
        ended_at=end_ts,
        status=status,
        obstacle_tag=cleaned_obstacle,
        outcome_note=_clean_text(outcome_note),
        interruption_count=int(interruption_count),
    )
    db.session.add(session)
    db.session.commit()
    return session


def list_focus_sessions(user_id: int, *, limit: int = 30) -> list[FocusSession]:
    """List a user's focus sessions ordered newest first."""
    stmt = (
        select(FocusSession)
        .options(
            selectinload(FocusSession.identity),
            selectinload(FocusSession.habit),
            selectinload(FocusSession.goal),
            selectinload(FocusSession.task),
        )
        .where(FocusSession.user_id == user_id)
        .order_by(
            FocusSession.session_date.desc(),
            FocusSession.started_at.desc(),
            FocusSession.id.desc(),
        )
        .limit(limit)
    )
    return list(db.session.scalars(stmt).all())


def get_focus_summary_today(user_id: int, *, today_date: date) -> dict[str, int]:
    """Summarize today's focus work minutes, completed sessions, breaks, and interruptions."""
    rows = list(
        db.session.scalars(
            select(FocusSession).where(
                FocusSession.user_id == user_id,
                FocusSession.session_date == today_date,
                FocusSession.status != "in_progress",
            )
        ).all()
    )
    work_rows = [r for r in rows if r.session_type in FOCUS_WORK_TYPES]
    break_rows = [r for r in rows if r.session_type not in FOCUS_WORK_TYPES]
    return {
        "work_minutes_today": sum(r.actual_minutes for r in work_rows),
        "work_sessions_today": sum(1 for r in work_rows if r.status in ("completed", "interrupted")),
        "break_sessions_today": len(break_rows),
        "interruptions_today": sum(r.interruption_count for r in work_rows),
    }


def serialize_focus_session(session: FocusSession, *, now_utc: datetime | None = None) -> dict:
    """Convert a FocusSession into a JSON-serializable dictionary for the timer UI."""
    now_ts = _ensure_utc(now_utc or utc_now())
    start_ts = _ensure_utc(session.started_at)
    planned_seconds = int(session.planned_minutes) * 60
    if session.status == "in_progress":
        elapsed_seconds = max(0, int((now_ts - start_ts).total_seconds()))
    else:
        elapsed_seconds = int(session.actual_minutes) * 60
    remaining_seconds = max(0, planned_seconds - elapsed_seconds)

    return {
        "id": session.id,
        "session_type": session.session_type,
        "session_type_label": FOCUS_SESSION_TYPE_LABELS.get(session.session_type, session.session_type),
        "status": session.status,
        "session_date": session.session_date.isoformat(),
        "planned_minutes": session.planned_minutes,
        "actual_minutes": session.actual_minutes,
        "started_at": start_ts.isoformat(),
        "ended_at": _ensure_utc(session.ended_at).isoformat() if session.ended_at else None,
        "elapsed_seconds": elapsed_seconds,
        "remaining_seconds": remaining_seconds,
        "interruption_count": session.interruption_count,
        "interruption_list": session.interruption_list,
        "intention_note": session.intention_note,
        "outcome_note": session.outcome_note,
        "obstacle_tag": session.obstacle_tag,
        "identity_id": session.identity_id,
        "identity_name": session.identity.name if session.identity else None,
        "habit_id": session.habit_id,
        "habit_title": session.habit.title if session.habit else None,
        "goal_id": session.goal_id,
        "goal_title": session.goal.title if session.goal else None,
        "task_id": session.task_id,
        "task_title": session.task.title if session.task else None,
    }
