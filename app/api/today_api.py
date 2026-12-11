"""JSON API v1 endpoints for Today execution, habit check-ins, and task toggles."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.domain.constants import EVALUATED_HABIT_STATE_LABELS
from app.services.commitment_service import (
    CommitmentNotFoundError,
    CommitmentServiceError,
    fulfill_commitment,
)
from app.services.daily_tracking_service import build_daily_dashboard_context
from app.services.habit_service import (
    HabitNotFoundError,
    HabitServiceError,
    record_habit_practice,
)
from app.services.task_service import (
    TaskNotFoundError,
    TaskServiceError,
    create_task,
    get_task_for_user,
    toggle_task_completion,
    update_task,
)
from app.services.timezone_service import local_today
from app.utils.inputs import parse_iso_date

today_api_bp = Blueprint("today_api", __name__, url_prefix="/api/v1/today")


def _serialize_habit_item(item: dict) -> dict:
    habit = item["habit"]
    log = item["log"]
    completed_local = item["completed_at_local"]
    return {
        "habit_id": habit.id,
        "title": habit.title,
        "habit_type": habit.habit_type,
        "target_display": habit.target_display,
        "minimum_version": habit.minimum_version,
        "schedule_summary": item["schedule_summary"],
        "is_scheduled": item["is_scheduled"],
        "state": item["state"],
        "state_label": item["state_label"],
        "progress_pct": item["progress_pct"],
        "achieved_value": log.achieved_value if log else None,
        "experienced_difficulty": log.experienced_difficulty if log else None,
        "obstacle_tag": log.obstacle_tag if log else None,
        "note": log.note if log else None,
        "completed_at": log.completed_at.isoformat() if (log and log.completed_at) else None,
        "completed_at_local_label": completed_local.strftime("%H:%M") if completed_local else None,
    }


def _serialize_task(task) -> dict:
    return {
        "id": task.id,
        "title": task.title,
        "priority": task.priority,
        "status": task.status,
        "is_completed": task.is_completed,
        "scheduled_date": task.scheduled_date.isoformat(),
        "due_date": task.due_date.isoformat() if task.due_date else None,
        "rescheduled_count": task.rescheduled_count,
    }


@today_api_bp.get("")
@login_required
def get_today_overview():
    """Return the user's daily execution state for today or ?date=YYYY-MM-DD."""
    raw_date = request.args.get("date")
    parsed_date = parse_iso_date(raw_date)
    if raw_date and parsed_date is None:
        return jsonify({"error": "validation_error", "message": "Invalid date format. Use YYYY-MM-DD."}), 400

    ctx = build_daily_dashboard_context(current_user, target_date=parsed_date)
    return (
        jsonify(
            {
                "data": {
                    "local_today": ctx["local_today"].isoformat(),
                    "target_date": ctx["target_date"].isoformat(),
                    "timezone": current_user.timezone,
                    "summary": ctx["summary"],
                    "scheduled_habits": [_serialize_habit_item(r) for r in ctx["scheduled_habits"]],
                    "unscheduled_habits": [_serialize_habit_item(r) for r in ctx["unscheduled_habits"]],
                    "tasks": [_serialize_task(t) for t in ctx["today_tasks"]],
                    "upcoming_commitments": [
                        {
                            "id": c.id,
                            "title": c.title,
                            "due_date": c.due_date.isoformat(),
                            "status": c.status,
                        }
                        for c in ctx["upcoming_commitments"]
                    ],
                }
            }
        ),
        200,
    )


@today_api_bp.put("/habits/<int:habit_id>/logs/<date_str>")
@login_required
def upsert_habit_log(habit_id: int, date_str: str):
    """Idempotently record or update habit progress for a specific local calendar date."""
    log_date = parse_iso_date(date_str)
    if log_date is None:
        return jsonify({"error": "validation_error", "message": "Invalid date format. Use YYYY-MM-DD."}), 400

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "bad_request", "message": "JSON payload required."}), 400

    status = payload.get("status", "completed")
    raw_val = payload.get("achieved_value")
    achieved_val = None
    if raw_val not in (None, ""):
        try:
            achieved_val = float(raw_val)
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "Achieved value must be numeric."}), 400

    raw_diff = payload.get("experienced_difficulty")
    exp_diff = None
    if raw_diff not in (None, ""):
        try:
            exp_diff = int(raw_diff)
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "Difficulty must be an integer 1–5."}), 400

    try:
        record_habit_practice(
            current_user.id,
            habit_id,
            log_date=log_date,
            status=status,
            achieved_value=achieved_val,
            experienced_difficulty=exp_diff,
            obstacle_tag=payload.get("obstacle_tag"),
            note=payload.get("note"),
            add_to_evidence=bool(payload.get("add_to_evidence", False)),
        )
    except HabitNotFoundError:
        return jsonify({"error": "not_found", "message": "Habit not found."}), 404
    except HabitServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    ctx = build_daily_dashboard_context(current_user, target_date=log_date)
    updated_item = next(
        (
            r
            for r in (*ctx["scheduled_habits"], *ctx["unscheduled_habits"])
            if r["habit"].id == habit_id
        ),
        None,
    )
    return (
        jsonify(
            {
                "data": {
                    "habit_state": _serialize_habit_item(updated_item) if updated_item else None,
                    "habit_strip": ctx["habit_strips"].get(habit_id, []),
                    "summary": ctx["summary"],
                    "state_labels": EVALUATED_HABIT_STATE_LABELS,
                }
            }
        ),
        200,
    )


@today_api_bp.post("/tasks")
@login_required
def create_task_api():
    """Quick-create a daily priority task inline from the Command Center."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "bad_request", "message": "JSON payload required."}), 400

    target_date = (
        parse_iso_date(payload.get("scheduled_date"))
        or parse_iso_date(payload.get("target_date"))
        or local_today(current_user.timezone)
    )
    priority = (payload.get("priority") or "medium").strip().lower()

    try:
        task = create_task(
            current_user.id,
            title=str(payload.get("title") or ""),
            scheduled_date=target_date,
            priority=priority,
            identity_id=payload.get("identity_id"),
            goal_id=payload.get("goal_id"),
        )
    except TaskServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    ctx = build_daily_dashboard_context(current_user, target_date=target_date)
    return (
        jsonify(
            {
                "data": {
                    "task": _serialize_task(task),
                    "summary": ctx["summary"],
                }
            }
        ),
        201,
    )


@today_api_bp.patch("/tasks/<int:task_id>")
@login_required
def patch_task_api(task_id: int):
    """Inline-update a task's title or priority from the Command Center."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "bad_request", "message": "JSON payload required."}), 400

    target_date = parse_iso_date(payload.get("target_date")) or local_today(current_user.timezone)
    try:
        existing = get_task_for_user(current_user.id, task_id)
        updated = update_task(
            current_user.id,
            task_id,
            title=str(payload.get("title") if "title" in payload else existing.title),
            description=existing.description,
            priority=str(payload.get("priority") or existing.priority),
            scheduled_date=existing.scheduled_date,
            due_date=existing.due_date,
            status=existing.status,
            identity_id=existing.identity_id,
            goal_id=existing.goal_id,
        )
    except TaskNotFoundError:
        return jsonify({"error": "not_found", "message": "Task not found."}), 404
    except TaskServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    ctx = build_daily_dashboard_context(current_user, target_date=target_date)
    return (
        jsonify(
            {
                "data": {
                    "task": _serialize_task(updated),
                    "summary": ctx["summary"],
                }
            }
        ),
        200,
    )


@today_api_bp.post("/tasks/<int:task_id>/toggle")
@login_required
def toggle_task_api(task_id: int):
    """Toggle a daily task between completed and pending and return updated summary."""
    payload = request.get_json(silent=True) or {}
    target_date = parse_iso_date(payload.get("target_date")) or local_today(current_user.timezone)
    try:
        task = toggle_task_completion(current_user.id, task_id)
    except TaskNotFoundError:
        return jsonify({"error": "not_found", "message": "Task not found."}), 404

    ctx = build_daily_dashboard_context(current_user, target_date=target_date)
    return (
        jsonify(
            {
                "data": {
                    "task": _serialize_task(task),
                    "summary": ctx["summary"],
                }
            }
        ),
        200,
    )


@today_api_bp.post("/commitments/<int:commitment_id>/fulfill")
@login_required
def fulfill_commitment_api(commitment_id: int):
    """One-tap fulfillment of an active commitment from the Command Center."""
    payload = request.get_json(silent=True) or {}
    target_date = parse_iso_date(payload.get("target_date")) or local_today(current_user.timezone)
    try:
        commitment = fulfill_commitment(
            current_user.id,
            commitment_id,
            outcome_note=payload.get("outcome_note"),
            fulfillment_date=target_date,
            add_to_evidence=True,
        )
    except CommitmentNotFoundError:
        return jsonify({"error": "not_found", "message": "Commitment not found."}), 404
    except CommitmentServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    ctx = build_daily_dashboard_context(current_user, target_date=target_date)
    return (
        jsonify(
            {
                "data": {
                    "commitment": {
                        "id": commitment.id,
                        "title": commitment.title,
                        "status": commitment.status,
                    },
                    "remaining_count": len(ctx["upcoming_commitments"]),
                }
            }
        ),
        200,
    )
