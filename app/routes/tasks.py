"""Daily Task web routes."""

from __future__ import annotations

from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from wtforms.fields.choices import SelectChoice

from app.domain.constants import TASK_PRIORITIES
from app.extensions import db
from app.forms.task_forms import DailyTaskForm
from app.models.goal import Goal
from app.services.identity_service import list_identities
from app.services.task_service import (
    TaskNotFoundError,
    TaskServiceError,
    create_task,
    delete_task,
    get_task_for_user,
    list_tasks,
    reschedule_task,
    toggle_task_completion,
    update_task,
)
from app.services.timezone_service import local_today

tasks_bp = Blueprint("tasks", __name__, url_prefix="/tasks")


def populate_task_form_choices(form, user_id: int) -> None:
    """Populate Identity and Goal select options scoped strictly to user_id."""
    identities = list_identities(user_id, view="active")
    form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
        SelectChoice(str(i.id), i.name) for i in identities
    ]
    goals = list(
        db.session.scalars(
            select(Goal)
            .where(Goal.user_id == user_id, Goal.status == "active")
            .order_by(Goal.title.asc())
        ).all()
    )
    form.goal_id.choices = [SelectChoice("0", "No goal linked")] + [
        SelectChoice(str(g.id), g.title) for g in goals
    ]


def _safe_return_target(next_date_str: str | None) -> str:
    if request.form.get("return_to") == "dashboard":
        if next_date_str:
            return url_for("main.today_for_date", date_str=next_date_str)
        return url_for("main.index")
    return url_for("tasks.list_view")


@tasks_bp.get("/")
@login_required
def list_view():
    """List daily tasks with view and priority filters."""
    today = local_today(current_user.timezone)
    view = request.args.get("view", "today")
    if view not in ("today", "overdue", "upcoming", "completed", "all"):
        view = "today"

    priority = request.args.get("priority", "")
    if priority not in TASK_PRIORITIES:
        priority = ""

    tasks = list_tasks(
        current_user.id,
        view=view,
        reference_date=today,
        priority=priority or None,
    )
    return render_template(
        "tasks/list.html",
        tasks=tasks,
        view=view,
        selected_priority=priority,
        local_today=today,
        tomorrow=today + timedelta(days=1),
    )


@tasks_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_view():
    """Create a new daily task."""
    today = local_today(current_user.timezone)
    form = DailyTaskForm(scheduled_date=today)
    populate_task_form_choices(form, current_user.id)

    if form.validate_on_submit():
        try:
            task = create_task(
                current_user.id,
                title=form.title.data,
                description=form.description.data,
                priority=form.priority.data,
                scheduled_date=form.scheduled_date.data,
                due_date=form.due_date.data,
                identity_id=form.identity_id.data or None,
                goal_id=form.goal_id.data or None,
            )
        except TaskNotFoundError:
            abort(404)
        except TaskServiceError as exc:
            flash(str(exc), "warning")
            return render_template("tasks/form.html", form=form, mode="create"), 400

        flash(f"Task added: {task.title}", "success")
        return redirect(_safe_return_target(task.scheduled_date.isoformat()))

    return render_template("tasks/form.html", form=form, mode="create")


@tasks_bp.route("/<int:task_id>/edit", methods=["GET", "POST"])
@login_required
def edit_view(task_id: int):
    """Edit an existing daily task."""
    try:
        task = get_task_for_user(current_user.id, task_id)
    except TaskNotFoundError:
        abort(404)

    form = DailyTaskForm(obj=task)
    populate_task_form_choices(form, current_user.id)
    if request.method == "GET":
        form.identity_id.data = task.identity_id or 0
        form.goal_id.data = task.goal_id or 0

    if form.validate_on_submit():
        try:
            update_task(
                current_user.id,
                task.id,
                title=form.title.data,
                description=form.description.data,
                priority=form.priority.data,
                scheduled_date=form.scheduled_date.data,
                due_date=form.due_date.data,
                identity_id=form.identity_id.data or None,
                goal_id=form.goal_id.data or None,
            )
        except TaskNotFoundError:
            abort(404)
        except TaskServiceError as exc:
            flash(str(exc), "warning")
            return render_template("tasks/form.html", form=form, mode="edit", task=task), 400

        flash("Task updated.", "success")
        return redirect(url_for("tasks.list_view"))

    return render_template("tasks/form.html", form=form, mode="edit", task=task)


@tasks_bp.post("/<int:task_id>/toggle")
@login_required
def toggle_view(task_id: int):
    """Toggle task completion status."""
    try:
        task = toggle_task_completion(current_user.id, task_id)
    except TaskNotFoundError:
        abort(404)

    flash(
        f"Completed: {task.title}" if task.is_completed else f"Reopened: {task.title}",
        "success" if task.is_completed else "info",
    )
    return redirect(_safe_return_target(request.form.get("target_date")))


@tasks_bp.post("/<int:task_id>/reschedule")
@login_required
def reschedule_view(task_id: int):
    """Reschedule an incomplete task to today, tomorrow, or an explicit date."""
    today = local_today(current_user.timezone)
    preset = request.form.get("preset")
    raw_date = request.form.get("scheduled_date")

    if preset == "today":
        new_date = today
    elif preset == "tomorrow":
        new_date = today + timedelta(days=1)
    elif raw_date:
        try:
            new_date = date.fromisoformat(raw_date)
        except ValueError:
            flash("Please provide a valid reschedule date.", "warning")
            return redirect(_safe_return_target(request.form.get("target_date")))
    else:
        flash("Please choose a target date.", "warning")
        return redirect(_safe_return_target(request.form.get("target_date")))

    try:
        task = reschedule_task(current_user.id, task_id, new_scheduled_date=new_date)
    except TaskNotFoundError:
        abort(404)
    except TaskServiceError as exc:
        flash(str(exc), "warning")
        return redirect(_safe_return_target(request.form.get("target_date")))

    flash(f"Rescheduled '{task.title}' to {new_date.strftime('%b %d, %Y')}.", "info")
    return redirect(_safe_return_target(request.form.get("target_date")))


@tasks_bp.post("/<int:task_id>/delete")
@login_required
def delete_view(task_id: int):
    """Delete a user-owned daily task."""
    try:
        delete_task(current_user.id, task_id)
    except TaskNotFoundError:
        abort(404)
    flash("Task deleted.", "info")
    return redirect(_safe_return_target(request.form.get("target_date")))
