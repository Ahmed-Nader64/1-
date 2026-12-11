"""Web routes for Behavioral Analytics and FullCalendar View."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, flash, render_template, request
from flask_login import current_user, login_required

from app.services.analytics_service import (
    AnalyticsValidationError,
    build_analytics_overview,
)
from app.services.timezone_service import local_today
from app.utils.inputs import parse_iso_date

analytics_bp = Blueprint("analytics", __name__)


def _parse_habit_ids(raw_values: list[str]) -> list[int]:
    ids: list[int] = []
    for raw in raw_values:
        for part in raw.split(","):
            part = part.strip()
            if part.isdigit():
                ids.append(int(part))
    return list(dict.fromkeys(ids))


@analytics_bp.get("/analytics/")
@login_required
def overview_view():
    """Render the comprehensive Chart.js Behavioral Analytics workspace."""
    range_key = request.args.get("range", "30d")
    raw_start = request.args.get("start")
    raw_end = request.args.get("end")
    start_date = parse_iso_date(raw_start)
    end_date = parse_iso_date(raw_end)
    habit_ids = _parse_habit_ids(request.args.getlist("habit_ids"))

    if (raw_start and start_date is None) or (raw_end and end_date is None):
        flash("Invalid custom date format; defaulted to 30-day overview.", "warning")
        start_date = None
        end_date = None

    try:
        overview = build_analytics_overview(
            current_user,
            range_key=range_key,
            start_date=start_date,
            end_date=end_date,
            habit_ids=habit_ids or None,
        )
    except AnalyticsValidationError as exc:
        flash(str(exc), "warning")
        overview = build_analytics_overview(current_user, range_key="30d")

    return render_template("analytics/overview.html", overview=overview)


@analytics_bp.get("/analytics/calendar")
@login_required
def calendar_view():
    """Render the FullCalendar behavioral timeline and day breakdown view."""
    today = local_today(current_user.timezone)
    return render_template("analytics/calendar.html", local_today=today)
