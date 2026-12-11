"""JSON API v1 endpoints for live Focus Timer state transitions."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.services.focus_service import (
    FocusConflictError,
    FocusNotFoundError,
    FocusServiceError,
    finish_focus_session,
    get_active_focus_session,
    get_focus_summary_today,
    record_focus_interruption,
    serialize_focus_session,
    start_focus_session,
)
from app.services.timezone_service import local_today
from app.utils.inputs import parse_iso_date, parse_positive_int

focus_api_bp = Blueprint("focus_api", __name__, url_prefix="/api/v1/focus")


@focus_api_bp.get("/active")
@login_required
def get_active_api():
    """Return active live focus session (if any) and today's focus summary."""
    today = local_today(current_user.timezone)
    session = get_active_focus_session(current_user.id)
    summary = get_focus_summary_today(current_user.id, today_date=today)
    return jsonify(
        {
            "active": serialize_focus_session(session) if session else None,
            "summary": summary,
        }
    )


@focus_api_bp.post("/start")
@login_required
def start_focus_api():
    """Start a server-backed live focus or break timer."""
    payload = request.get_json(silent=True) or {}
    today = local_today(current_user.timezone)
    session_date = parse_iso_date(payload.get("session_date")) or today

    planned_raw = payload.get("planned_minutes")
    planned_val: int | None = None
    if planned_raw not in (None, ""):
        try:
            planned_val = int(planned_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "Invalid planned_minutes value."}), 400

    try:
        session = start_focus_session(
            current_user.id,
            session_date=session_date,
            session_type=str(payload.get("session_type") or "pomodoro"),
            planned_minutes=planned_val,
            intention_note=payload.get("intention_note"),
            identity_id=parse_positive_int(payload.get("identity_id")),
            habit_id=parse_positive_int(payload.get("habit_id")),
            goal_id=parse_positive_int(payload.get("goal_id")),
            task_id=parse_positive_int(payload.get("task_id")),
        )
    except FocusConflictError as exc:
        active = get_active_focus_session(current_user.id)
        return (
            jsonify(
                {
                    "error": "conflict",
                    "message": str(exc),
                    "active": serialize_focus_session(active) if active else None,
                }
            ),
            409,
        )
    except FocusNotFoundError as exc:
        return jsonify({"error": "not_found", "message": str(exc)}), 404
    except FocusServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    return (
        jsonify(
            {
                "session": serialize_focus_session(session),
                "summary": get_focus_summary_today(current_user.id, today_date=today),
            }
        ),
        201,
    )


@focus_api_bp.post("/<int:session_id>/interrupt")
@login_required
def interrupt_focus_api(session_id: int):
    """Record an interruption on the active focus session without stopping it."""
    payload = request.get_json(silent=True) or {}
    try:
        session = record_focus_interruption(
            current_user.id,
            session_id,
            note=payload.get("note"),
        )
    except FocusNotFoundError as exc:
        return jsonify({"error": "not_found", "message": str(exc)}), 404
    except FocusServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    return jsonify({"session": serialize_focus_session(session)})


@focus_api_bp.post("/<int:session_id>/finish")
@login_required
def finish_focus_api(session_id: int):
    """Complete, interrupt, or stop an active focus session with optional task/habit follow-through."""
    payload = request.get_json(silent=True) or {}
    today = local_today(current_user.timezone)

    actual_raw = payload.get("actual_minutes")
    actual_val: int | None = None
    if actual_raw not in (None, ""):
        try:
            actual_val = int(actual_raw)
        except (TypeError, ValueError):
            return jsonify({"error": "validation_error", "message": "Invalid actual_minutes value."}), 400

    try:
        session = finish_focus_session(
            current_user.id,
            session_id,
            status=str(payload.get("status") or "completed"),
            actual_minutes=actual_val,
            obstacle_tag=payload.get("obstacle_tag"),
            outcome_note=payload.get("outcome_note"),
            mark_task_done=bool(payload.get("mark_task_done", False)),
            mark_habit_done=bool(payload.get("mark_habit_done", False)),
            local_today_date=today,
        )
    except FocusNotFoundError as exc:
        return jsonify({"error": "not_found", "message": str(exc)}), 404
    except FocusServiceError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    return jsonify(
        {
            "session": serialize_focus_session(session),
            "summary": get_focus_summary_today(current_user.id, today_date=today),
        }
    )
