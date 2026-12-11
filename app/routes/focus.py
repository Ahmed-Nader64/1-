"""Web routes for the Focus Timer & Session Tracking System."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from wtforms.fields.choices import SelectChoice

from app.domain.constants import OBSTACLE_TAG_CHOICES
from app.extensions import db
from app.forms.focus_forms import FocusSessionForm
from app.models.goal import Goal
from app.models.task import DailyTask
from app.services.focus_service import (
    FocusNotFoundError,
    FocusServiceError,
    get_active_focus_session,
    get_focus_summary_today,
    list_focus_sessions,
    log_focus_session,
    serialize_focus_session,
)
from app.services.habit_service import list_habits
from app.services.identity_service import list_identities
from app.services.timezone_service import local_today

focus_bp = Blueprint("focus", __name__)


def _load_focus_links(user_id: int) -> tuple[list, list, list, list]:
    identities = list_identities(user_id, view="active")
    habits = list_habits(user_id, view="active")
    goals = list(
        db.session.scalars(
            select(Goal)
            .where(Goal.user_id == user_id, Goal.status == "active")
            .order_by(Goal.title.asc())
        ).all()
    )
    tasks = list(
        db.session.scalars(
            select(DailyTask)
            .where(
                DailyTask.user_id == user_id,
                DailyTask.status.in_(("pending", "in_progress")),
            )
            .order_by(DailyTask.scheduled_date.asc(), DailyTask.priority.desc(), DailyTask.id.desc())
        ).all()
    )
    return identities, habits, goals, tasks


@focus_bp.route("/focus", methods=["GET", "POST"])
@login_required
def index_view():
    """Live Pomodoro/custom focus timer workspace plus manual focus session log."""
    today = local_today(current_user.timezone)
    default_mins = current_user.default_focus_minutes or 25
    form = FocusSessionForm(
        session_date=today,
        session_type="pomodoro",
        planned_minutes=default_mins,
        actual_minutes=default_mins,
        interruption_count=0,
    )
    identities, habits, goals, tasks = _load_focus_links(current_user.id)

    form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
        SelectChoice(str(i.id), i.name) for i in identities
    ]
    form.habit_id.choices = [SelectChoice("0", "No habit linked")] + [
        SelectChoice(str(h.id), h.title) for h in habits
    ]
    form.goal_id.choices = [SelectChoice("0", "No goal linked")] + [
        SelectChoice(str(g.id), g.title) for g in goals
    ]
    form.task_id.choices = [SelectChoice("0", "No task linked")] + [
        SelectChoice(str(t.id), f"{t.title} ({t.scheduled_date.strftime('%b %d')})") for t in tasks
    ]

    if form.validate_on_submit():
        try:
            log_focus_session(
                current_user.id,
                session_date=form.session_date.data,
                session_type=form.session_type.data or "pomodoro",
                planned_minutes=form.planned_minutes.data,
                actual_minutes=form.actual_minutes.data,
                status=form.status.data,
                interruption_count=form.interruption_count.data or 0,
                intention_note=form.intention_note.data,
                obstacle_tag=form.obstacle_tag.data,
                outcome_note=form.outcome_note.data,
                identity_id=form.identity_id.data or None,
                habit_id=form.habit_id.data or None,
                goal_id=form.goal_id.data or None,
                task_id=form.task_id.data or None,
            )
            flash("Focus session recorded.", "success")
            return redirect(url_for("focus.index_view"))
        except FocusNotFoundError:
            abort(404)
        except FocusServiceError as exc:
            flash(str(exc), "warning")

    active_session = get_active_focus_session(current_user.id)
    active_payload = serialize_focus_session(active_session) if active_session else None
    sessions = list_focus_sessions(current_user.id, limit=30)
    today_summary = get_focus_summary_today(current_user.id, today_date=today)

    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "focus/index.html",
            form=form,
            sessions=sessions,
            active_session=active_session,
            active_payload=active_payload,
            today_summary=today_summary,
            identities=identities,
            habits=habits,
            goals=goals,
            tasks=tasks,
            obstacle_choices=OBSTACLE_TAG_CHOICES,
            default_focus_minutes=default_mins,
        ),
        status_code,
    )
