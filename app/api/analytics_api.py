"""JSON API v1 endpoints powering Chart.js and FullCalendar in FORGE."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, jsonify, request
from flask_login import current_user, login_required

from app.services.analytics_service import (
    AnalyticsValidationError,
    build_analytics_overview,
    build_calendar_events,
    build_day_detail,
)

analytics_api_bp = Blueprint("analytics_api", __name__, url_prefix="/api/v1/analytics")


def _parse_date_param(raw: str | None) -> date | None:
    if not raw:
        return None
    # FullCalendar sends ISO datetimes like 2026-12-01T00:00:00Z -> take first 10 chars
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


@analytics_api_bp.get("/overview")
@login_required
def overview_api():
    """Return full Chart.js payload, separate indicators, comparisons, and interpretations."""
    range_key = request.args.get("range", "30d")
    raw_start = request.args.get("start")
    raw_end = request.args.get("end")
    start_date = _parse_date_param(raw_start)
    end_date = _parse_date_param(raw_end)

    if (raw_start and start_date is None) or (raw_end and end_date is None):
        return jsonify({"error": "validation_error", "message": "Invalid date format. Use YYYY-MM-DD."}), 400

    habit_ids: list[int] = []
    for raw in request.args.getlist("habit_ids"):
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit():
                habit_ids.append(int(part))

    try:
        data = build_analytics_overview(
            current_user,
            range_key=range_key,
            start_date=start_date,
            end_date=end_date,
            habit_ids=habit_ids or None,
        )
    except AnalyticsValidationError as exc:
        return jsonify({"error": "validation_error", "message": str(exc)}), 400

    return jsonify({"data": data}), 200


@analytics_api_bp.get("/calendar")
@login_required
def calendar_events_api():
    """Return FullCalendar event array for the requested [start, end] range."""
    raw_start = request.args.get("start")
    raw_end = request.args.get("end")
    start_date = _parse_date_param(raw_start)
    end_date = _parse_date_param(raw_end)

    if start_date is None or end_date is None or start_date > end_date:
        return jsonify({"error": "validation_error", "message": "Valid start and end dates are required."}), 400
    if (end_date - start_date).days > 120:
        return jsonify({"error": "validation_error", "message": "Calendar range cannot exceed 120 days."}), 400

    events = build_calendar_events(current_user, start_date=start_date, end_date=end_date)
    return jsonify(events), 200


@analytics_api_bp.get("/day/<date_str>")
@login_required
def day_detail_api(date_str: str):
    """Return detailed behavioral summary for a single clicked calendar date."""
    target_date = _parse_date_param(date_str)
    if target_date is None:
        return jsonify({"error": "validation_error", "message": "Invalid date format. Use YYYY-MM-DD."}), 400

    detail = build_day_detail(current_user, target_date=target_date)
    return jsonify({"data": detail}), 200
