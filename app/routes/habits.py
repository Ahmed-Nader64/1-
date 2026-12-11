"""Habit Management web routes."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from wtforms.fields.choices import SelectChoice

from app.domain.constants import (
    HABIT_STATUSES,
    HABIT_TYPES,
    HABIT_TYPE_LABELS,
    IDENTITY_CATEGORIES,
    IDENTITY_CATEGORY_LABELS,
    decode_weekdays_mask,
    encode_weekdays_mask,
)
from app.forms.habit_forms import (
    ChangeTargetForm,
    HabitForm,
    HabitPracticeLogForm,
    HabitStackForm,
    RescheduleHabitForm,
)
from app.services.habit_service import (
    HabitNotFoundError,
    HabitServiceError,
    add_habit_stack,
    change_habit_status,
    change_habit_target,
    count_habits_by_status,
    create_habit,
    get_habit_for_user,
    get_habit_history_stats,
    get_habit_stack_chains,
    list_habit_stacks,
    list_habits,
    record_habit_practice,
    remove_habit_stack,
    reschedule_habit,
    update_habit,
)
from app.services.identity_service import list_identities
from app.services.timezone_service import local_today

habits_bp = Blueprint("habits", __name__, url_prefix="/habits")


def _populate_habit_form_choices(form: HabitForm, *, exclude_habit_id: int | None = None) -> None:
    identities = list_identities(current_user.id, view="active")
    form.identity_id.choices = [SelectChoice("0", "No identity linked yet")] + [
        SelectChoice(str(identity.id), identity.name) for identity in identities
    ]

    existing_habits = list_habits(current_user.id, view="all")
    stack_choices = [SelectChoice("0", "Do not stack right now")]
    for item in existing_habits:
        if exclude_habit_id and item.id == exclude_habit_id:
            continue
        if item.status != "archived":
            stack_choices.append(SelectChoice(str(item.id), item.title))
    form.stack_after_habit_id.choices = stack_choices


def _populate_stack_form(form: HabitStackForm) -> list:
    habits = [h for h in list_habits(current_user.id, view="all") if h.status != "archived"]
    choices = [SelectChoice(str(h.id), h.title) for h in habits]
    form.anchor_habit_id.choices = choices
    form.stacked_habit_id.choices = choices
    return habits


@habits_bp.get("/")
@login_required
def list_view():
    """List habits with status, type, identity, and category filters."""
    view = request.args.get("view", "active")
    if view not in (*HABIT_STATUSES, "all"):
        view = "active"

    habit_type = request.args.get("habit_type", "")
    if habit_type not in HABIT_TYPE_LABELS:
        habit_type = ""

    category = request.args.get("category", "")
    if category not in IDENTITY_CATEGORY_LABELS:
        category = ""

    raw_identity_id = request.args.get("identity_id", "")
    identity_id: int | None = None
    if raw_identity_id.isdigit():
        identity_id = int(raw_identity_id)

    habits = list_habits(
        current_user.id,
        view=view,
        habit_type=habit_type or None,
        identity_id=identity_id,
        category=category or None,
    )
    counts = count_habits_by_status(current_user.id)
    identities = list_identities(current_user.id, view="all")
    today = local_today(current_user.timezone)
    stats_by_id = {
        h.id: get_habit_history_stats(h, reference_date=today) for h in habits
    }

    return render_template(
        "habits/list.html",
        habits=habits,
        counts=counts,
        view=view,
        selected_type=habit_type,
        selected_category=category,
        selected_identity_id=identity_id,
        habit_types=HABIT_TYPES,
        categories=IDENTITY_CATEGORIES,
        identities=identities,
        stats_by_id=stats_by_id,
    )


@habits_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_view():
    """Create a new habit using Atomic Habits principles."""
    today = local_today(current_user.timezone)
    form = HabitForm(start_date=today)
    _populate_habit_form_choices(form)

    if request.method == "GET":
        preselected_identity = request.args.get("identity_id", "")
        if preselected_identity.isdigit():
            form.identity_id.data = int(preselected_identity)

    if form.validate_on_submit():
        try:
            habit = create_habit(
                current_user.id,
                title=form.title.data,
                description=form.description.data,
                category=form.category.data,
                identity_id=form.identity_id.data or None,
                habit_type=form.habit_type.data,
                start_date=form.start_date.data,
                target_value=form.target_value.data,
                target_unit=form.target_unit.data,
                minimum_version=form.minimum_version.data,
                difficulty=form.difficulty.data,
                schedule_type=form.schedule_type.data,
                weekdays_mask=encode_weekdays_mask(form.weekdays.data),
                times_per_week=form.times_per_week.data,
                interval_days=form.interval_days.data,
                preferred_time=form.preferred_time.data,
                reminder_enabled=form.reminder_enabled.data,
                reminder_time=form.reminder_time.data,
                cue_trigger=form.cue_trigger.data,
                cue_location=form.cue_location.data,
                routine_steps=form.routine_steps.data,
                motivation_note=form.motivation_note.data,
                environment_setup=form.environment_setup.data,
                reward_note=form.reward_note.data,
                bad_habit_trigger=form.bad_habit_trigger.data,
                environment_change=form.environment_change.data,
                friction_plan=form.friction_plan.data,
                alternative_behavior=form.alternative_behavior.data,
                status=form.status.data,
                stack_after_habit_id=form.stack_after_habit_id.data or None,
                transition_cue=form.transition_cue.data,
            )
        except HabitNotFoundError:
            abort(404)
        except HabitServiceError as exc:
            flash(str(exc), "warning")
            return render_template("habits/form.html", form=form, mode="create"), 400

        flash(f"Habit created: {habit.title}", "success")
        return redirect(url_for("habits.detail_view", habit_id=habit.id))

    return render_template("habits/form.html", form=form, mode="create")


@habits_bp.get("/<int:habit_id>")
@login_required
def detail_view(habit_id: int):
    """Display full habit design, schedules, revision history, stacks, and completion history."""
    try:
        habit = get_habit_for_user(current_user.id, habit_id)
    except HabitNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    stats = get_habit_history_stats(habit, reference_date=today)
    practice_form = HabitPracticeLogForm(
        prefix="log",
        log_date=today,
        add_to_evidence=bool(habit.identity_id),
    )

    return render_template(
        "habits/detail.html",
        habit=habit,
        stats=stats,
        practice_form=practice_form,
    )


@habits_bp.route("/<int:habit_id>/edit", methods=["GET", "POST"])
@login_required
def edit_view(habit_id: int):
    """Edit habit design and Atomic Habits fields without modifying historical logs."""
    try:
        habit = get_habit_for_user(current_user.id, habit_id)
    except HabitNotFoundError:
        abort(404)

    form = HabitForm(obj=habit)
    _populate_habit_form_choices(form, exclude_habit_id=habit.id)
    if request.method == "GET":
        form.identity_id.data = habit.identity_id or 0
        if habit.active_schedule:
            form.schedule_type.data = habit.active_schedule.schedule_type
            form.weekdays.data = decode_weekdays_mask(habit.active_schedule.weekdays_mask)
            form.times_per_week.data = habit.active_schedule.times_per_week or 3
            form.interval_days.data = habit.active_schedule.interval_days or 2
            form.preferred_time.data = habit.active_schedule.preferred_time
            form.reminder_enabled.data = habit.active_schedule.reminder_enabled
            form.reminder_time.data = habit.active_schedule.reminder_time

    if form.validate_on_submit():
        try:
            updated = update_habit(
                current_user.id,
                habit.id,
                title=form.title.data,
                description=form.description.data,
                category=form.category.data,
                identity_id=form.identity_id.data or None,
                habit_type=form.habit_type.data,
                start_date=form.start_date.data,
                target_value=form.target_value.data,
                target_unit=form.target_unit.data,
                minimum_version=form.minimum_version.data,
                difficulty=form.difficulty.data,
                cue_trigger=form.cue_trigger.data,
                cue_location=form.cue_location.data,
                routine_steps=form.routine_steps.data,
                motivation_note=form.motivation_note.data,
                environment_setup=form.environment_setup.data,
                reward_note=form.reward_note.data,
                bad_habit_trigger=form.bad_habit_trigger.data,
                environment_change=form.environment_change.data,
                friction_plan=form.friction_plan.data,
                alternative_behavior=form.alternative_behavior.data,
                status=form.status.data,
                reference_date=local_today(current_user.timezone),
            )
        except HabitNotFoundError:
            abort(404)
        except HabitServiceError as exc:
            flash(str(exc), "warning")
            return render_template("habits/form.html", form=form, mode="edit", habit=habit), 400

        flash("Habit updated. Historical logs were preserved.", "success")
        return redirect(url_for("habits.detail_view", habit_id=updated.id))

    return render_template("habits/form.html", form=form, mode="edit", habit=habit)


@habits_bp.post("/<int:habit_id>/status")
@login_required
def change_status_view(habit_id: int):
    """Pause, resume, graduate, or archive a habit without deleting historical records."""
    new_status = request.form.get("status", "")
    reason = request.form.get("reason")
    try:
        habit = change_habit_status(
            current_user.id,
            habit_id,
            new_status=new_status,
            reason=reason,
            reference_date=local_today(current_user.timezone),
        )
    except HabitNotFoundError:
        abort(404)
    except HabitServiceError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("habits.detail_view", habit_id=habit_id))

    flash(f"Habit '{habit.title}' marked as {habit.status}. Historical records preserved.", "info")
    return redirect(url_for("habits.detail_view", habit_id=habit.id))


@habits_bp.route("/<int:habit_id>/reschedule", methods=["GET", "POST"])
@login_required
def reschedule_view(habit_id: int):
    """Create a new effective-dated schedule for a habit while preserving past schedules."""
    try:
        habit = get_habit_for_user(current_user.id, habit_id)
    except HabitNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    active = habit.active_schedule
    form = RescheduleHabitForm(
        schedule_type=active.schedule_type if active else habit.schedule_type,
        weekdays=decode_weekdays_mask(active.weekdays_mask) if active else [],
        times_per_week=(active.times_per_week if active and active.times_per_week else 3),
        interval_days=(active.interval_days if active and active.interval_days else 2),
        preferred_time=active.preferred_time if active else None,
        reminder_enabled=active.reminder_enabled if active else False,
        reminder_time=active.reminder_time if active else None,
        effective_from=today,
    )

    if form.validate_on_submit():
        try:
            reschedule_habit(
                current_user.id,
                habit.id,
                schedule_type=form.schedule_type.data,
                weekdays_mask=encode_weekdays_mask(form.weekdays.data),
                times_per_week=form.times_per_week.data,
                interval_days=form.interval_days.data,
                preferred_time=form.preferred_time.data,
                reminder_enabled=form.reminder_enabled.data,
                reminder_time=form.reminder_time.data,
                effective_from=form.effective_from.data,
                change_note=form.change_note.data,
            )
        except HabitServiceError as exc:
            flash(str(exc), "warning")
            return render_template("habits/reschedule.html", habit=habit, form=form), 400

        flash("Schedule updated from the effective date. Prior history remains unchanged.", "success")
        return redirect(url_for("habits.detail_view", habit_id=habit.id))

    return render_template("habits/reschedule.html", habit=habit, form=form)


@habits_bp.route("/<int:habit_id>/target", methods=["GET", "POST"])
@login_required
def change_target_view(habit_id: int):
    """Non-destructively change target, 2-minute minimum version, or difficulty."""
    try:
        habit = get_habit_for_user(current_user.id, habit_id)
    except HabitNotFoundError:
        abort(404)

    form = ChangeTargetForm(
        target_value=habit.target_value,
        target_unit=habit.target_unit,
        minimum_version=habit.minimum_version,
        difficulty=habit.difficulty,
    )
    if form.validate_on_submit():
        try:
            change_habit_target(
                current_user.id,
                habit.id,
                target_value=form.target_value.data,
                target_unit=form.target_unit.data,
                minimum_version=form.minimum_version.data,
                difficulty=form.difficulty.data,
                effective_date=local_today(current_user.timezone),
                change_reason=form.change_reason.data,
            )
        except HabitServiceError as exc:
            flash(str(exc), "warning")
            return render_template("habits/target.html", habit=habit, form=form), 400

        flash("Target adjusted. Past logs keep their original target snapshots.", "success")
        return redirect(url_for("habits.detail_view", habit_id=habit.id))

    return render_template("habits/target.html", habit=habit, form=form)


@habits_bp.post("/<int:habit_id>/practice")
@login_required
def record_practice_view(habit_id: int):
    """Log habit completion/practice for immediate feedback and historical tracking."""
    try:
        habit = get_habit_for_user(current_user.id, habit_id)
    except HabitNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    form = HabitPracticeLogForm(prefix="log")
    if form.validate_on_submit():
        raw_diff = form.experienced_difficulty.data
        exp_diff = int(raw_diff) if raw_diff else None
        try:
            entry = record_habit_practice(
                current_user.id,
                habit.id,
                log_date=form.log_date.data,
                status=form.status.data,
                achieved_value=form.achieved_value.data,
                experienced_difficulty=exp_diff,
                obstacle_tag=form.obstacle_tag.data,
                note=form.note.data,
                add_to_evidence=form.add_to_evidence.data,
            )
            if entry.status in ("completed", "minimum_version") and habit.reward_note:
                flash(
                    f"Practice recorded. Reward reminder: {habit.reward_note}",
                    "success",
                )
            else:
                flash("Practice recorded in your completion history.", "success")
            return redirect(url_for("habits.detail_view", habit_id=habit.id))
        except HabitServiceError as exc:
            flash(str(exc), "warning")

    stats = get_habit_history_stats(habit, reference_date=today)
    return (
        render_template(
            "habits/detail.html",
            habit=habit,
            stats=stats,
            practice_form=form,
        ),
        400,
    )


@habits_bp.get("/stacks")
@login_required
def stacks_view():
    """Display habit stacking chains and allow connecting habits sequentially."""
    form = HabitStackForm()
    habits = _populate_stack_form(form)
    chains = get_habit_stack_chains(current_user.id)
    stacks = list_habit_stacks(current_user.id)
    return render_template(
        "habits/stacks.html",
        form=form,
        habits=habits,
        chains=chains,
        stacks=stacks,
    )


@habits_bp.post("/stacks/add")
@login_required
def add_stack_view():
    """Add a directed habit stack connection (After anchor -> stacked)."""
    form = HabitStackForm()
    habits = _populate_stack_form(form)

    if form.validate_on_submit():
        try:
            add_habit_stack(
                current_user.id,
                anchor_habit_id=form.anchor_habit_id.data,
                stacked_habit_id=form.stacked_habit_id.data,
                transition_cue=form.transition_cue.data,
            )
            flash("Habit stack connected.", "success")
            return redirect(url_for("habits.stacks_view"))
        except HabitNotFoundError:
            abort(404)
        except HabitServiceError as exc:
            flash(str(exc), "warning")

    chains = get_habit_stack_chains(current_user.id)
    stacks = list_habit_stacks(current_user.id)
    return (
        render_template(
            "habits/stacks.html",
            form=form,
            habits=habits,
            chains=chains,
            stacks=stacks,
        ),
        400,
    )


@habits_bp.post("/stacks/<int:stack_id>/remove")
@login_required
def remove_stack_view(stack_id: int):
    """Remove a habit stack link."""
    try:
        remove_habit_stack(current_user.id, stack_id)
    except HabitNotFoundError:
        abort(404)
    flash("Habit stack connection removed.", "info")
    return redirect(url_for("habits.stacks_view"))
