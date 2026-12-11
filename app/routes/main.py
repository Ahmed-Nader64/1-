"""Core foundation and Daily Execution Dashboard routes."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, abort, current_app, jsonify, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import text

from app.domain.constants import (
    EXPERIENCED_DIFFICULTY_CHOICES,
    HABIT_LOG_STATUS_CHOICES,
    OBSTACLE_TAG_CHOICES,
)
from app.extensions import db
from app.forms.task_forms import QuickTaskForm
from app.routes.tasks import populate_task_form_choices
from app.services.daily_tracking_service import build_daily_dashboard_context

main_bp = Blueprint("main", __name__)


def _render_daily_dashboard(target_date: date | None = None):
    ctx = build_daily_dashboard_context(current_user, target_date=target_date)
    quick_task_form = QuickTaskForm()
    populate_task_form_choices(quick_task_form, current_user.id)

    return render_template(
        "dashboard/index.html",
        **ctx,
        quick_task_form=quick_task_form,
        log_status_choices=HABIT_LOG_STATUS_CHOICES,
        difficulty_choices=EXPERIENCED_DIFFICULTY_CHOICES,
        obstacle_choices=OBSTACLE_TAG_CHOICES,
    )


@main_bp.get("/")
def index():
    """Render the welcome page for guests or the Today Execution Dashboard for signed-in users."""
    if current_user.is_authenticated:
        raw_date = request.args.get("date")
        parsed_date: date | None = None
        if raw_date:
            try:
                parsed_date = date.fromisoformat(raw_date)
            except ValueError:
                abort(400)
        return _render_daily_dashboard(parsed_date)
    return render_template("main/landing.html")


@main_bp.get("/today")
@login_required
def today_view():
    """Explicit Today route aliasing the authenticated Daily Execution Dashboard."""
    return _render_daily_dashboard()


@main_bp.get("/today/<date_str>")
@login_required
def today_for_date(date_str: str):
    """View and log behavioral execution for a specific local calendar date."""
    try:
        target_date = date.fromisoformat(date_str)
    except ValueError:
        abort(404)
    return _render_daily_dashboard(target_date)


@main_bp.get("/health")
def health():
    """Lightweight readiness probe checking database connectivity."""
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify({"status": "ok", "database": "connected"}), 200
    except Exception:
        current_app.logger.exception("Health check database probe failed.")
        return jsonify({"status": "degraded", "database": "unavailable"}), 503
