"""Web routes for Long-Term Goals, Milestones, and Evidence-Based Skill Assessments."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from wtforms.fields.choices import SelectChoice

from app.domain.constants import (
    GOAL_HORIZONS,
    GOAL_HORIZON_LABELS,
    GOAL_PRIORITIES,
    GOAL_PRIORITY_LABELS,
    GOAL_STATUSES,
    GOAL_STATUS_LABELS,
    IDENTITY_CATEGORY_LABELS,
)
from app.forms.goal_forms import GoalForm, GoalMilestoneForm, SkillAssessmentForm, SkillForm
from app.services.goal_service import (
    GoalNotFoundError,
    GoalServiceError,
    add_milestone,
    change_goal_status,
    create_goal,
    create_skill,
    delete_goal,
    delete_milestone,
    get_goal_detail_context,
    get_goal_for_user,
    get_skill_detail_context,
    get_skill_for_user,
    link_habit_to_goal,
    link_skill_to_goal,
    list_goals,
    list_skills,
    record_skill_assessment,
    reorder_milestone,
    toggle_milestone,
    unlink_habit_from_goal,
    unlink_skill_from_goal,
    update_goal,
)
from app.services.habit_service import list_habits
from app.services.identity_service import list_identities
from app.services.timezone_service import local_today
from app.utils.inputs import parse_positive_int

goals_bp = Blueprint("goals", __name__, url_prefix="/goals")


def _populate_goal_form_choices(form: GoalForm, user_id: int) -> None:
    identities = list_identities(user_id, view="all")
    habits = list_habits(user_id, view="all")
    skills = list_skills(user_id)

    form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
        SelectChoice(str(i.id), i.name) for i in identities
    ]
    form.habit_ids.choices = [SelectChoice(str(h.id), h.title) for h in habits if h.status != "archived"]
    form.skill_ids.choices = [SelectChoice(str(s.id), s.name) for s in skills]


@goals_bp.get("/")
@login_required
def list_view():
    """List short-, medium-, and long-term goals with filters and milestone progress."""
    horizon = request.args.get("horizon", "").strip() or None
    status = request.args.get("status", "").strip() or None
    category = request.args.get("category", "").strip() or None
    priority = request.args.get("priority", "").strip() or None
    identity_id = parse_positive_int(request.args.get("identity_id"))

    all_user_goals = list_goals(current_user.id)
    horizon_counts = {
        h: sum(1 for g in all_user_goals if g.horizon == h and g.status == "active")
        for h in GOAL_HORIZONS
    }

    goals = list_goals(
        current_user.id,
        horizon=horizon,
        status=status,
        category=category,
        priority=priority,
        identity_id=identity_id,
    )
    identities = list_identities(current_user.id, view="all")

    return render_template(
        "goals/list.html",
        goals=goals,
        horizon_counts=horizon_counts,
        identities=identities,
        horizon_choices=GOAL_HORIZON_LABELS,
        status_choices=GOAL_STATUS_LABELS,
        priority_choices=GOAL_PRIORITY_LABELS,
        category_choices=IDENTITY_CATEGORY_LABELS,
        filters={
            "horizon": horizon or "",
            "status": status or "",
            "category": category or "",
            "priority": priority or "",
            "identity_id": identity_id or 0,
        },
    )


@goals_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_view():
    """Create a new short-, medium-, or long-term goal with optional milestones and links."""
    today = local_today(current_user.timezone)
    form = GoalForm(start_date=today, horizon="medium_term", priority="medium", status="active")
    _populate_goal_form_choices(form, current_user.id)

    if request.method == "GET":
        req_horizon = request.args.get("horizon", "").strip()
        if req_horizon in GOAL_HORIZONS:
            form.horizon.data = req_horizon
        req_identity = parse_positive_int(request.args.get("identity_id"))
        if req_identity:
            form.identity_id.data = req_identity

    if form.validate_on_submit():
        try:
            goal = create_goal(
                current_user.id,
                title=form.title.data,
                description=form.description.data,
                motivation=form.why_it_matters.data,
                identity_id=form.identity_id.data or None,
                category=form.category.data,
                horizon=form.horizon.data,
                start_date=form.start_date.data,
                target_date=form.target_date.data,
                priority=form.priority.data,
                status=form.status.data,
                measurable_outcomes=form.measurable_outcomes.data,
                habit_ids=form.habit_ids.data,
                skill_ids=form.skill_ids.data,
                initial_milestones=form.initial_milestones.data,
            )
            flash("Goal created.", "success")
            return redirect(url_for("goals.detail_view", goal_id=goal.id))
        except GoalNotFoundError:
            abort(404)
        except GoalServiceError as exc:
            flash(str(exc), "warning")

    status_code = 400 if request.method == "POST" else 200
    return render_template("goals/form.html", form=form, mode="create", goal=None), status_code


@goals_bp.route("/skills", methods=["GET", "POST"])
@login_required
def skills_list_view():
    """List user skills and create new evidence-tracked skills (starting not_assessed)."""
    form = SkillForm()
    identities = list_identities(current_user.id, view="all")
    goals = list_goals(current_user.id)
    form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
        SelectChoice(str(i.id), i.name) for i in identities
    ]
    form.goal_id.choices = [SelectChoice("0", "None")] + [
        SelectChoice(str(g.id), g.title) for g in goals
    ]

    if request.method == "GET":
        req_goal = parse_positive_int(request.args.get("goal_id"))
        if req_goal:
            form.goal_id.data = req_goal

    if form.validate_on_submit():
        try:
            skill = create_skill(
                current_user.id,
                name=form.name.data,
                category=form.category.data,
                description=form.description.data,
                identity_id=form.identity_id.data or None,
                goal_id=form.goal_id.data or None,
            )
            flash(
                f"Skill '{skill.name}' created at 'Not Yet Assessed'. Record an evidence assessment when ready.",
                "success",
            )
            return redirect(url_for("goals.skill_detail_view", skill_id=skill.id))
        except GoalNotFoundError:
            abort(404)
        except GoalServiceError as exc:
            flash(str(exc), "warning")

    skills = list_skills(current_user.id)
    status_code = 400 if request.method == "POST" else 200
    return render_template("goals/skills_list.html", skills=skills, form=form), status_code


@goals_bp.route("/skills/<int:skill_id>", methods=["GET", "POST"])
@login_required
def skill_detail_view(skill_id: int):
    """Display skill details, supporting evidence/activity, and record manual skill assessments."""
    try:
        ctx = get_skill_detail_context(current_user.id, skill_id)
    except GoalNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    skill = ctx["skill"]
    form = SkillAssessmentForm(assessed_date=today)
    if skill.current_level != "not_assessed" and request.method == "GET":
        form.assessed_level.data = skill.current_level

    user_goals = list_goals(current_user.id)
    form.goal_id.choices = [SelectChoice("0", "No goal linked")] + [
        SelectChoice(str(g.id), g.title) for g in user_goals
    ]
    form.learning_record_id.choices = [SelectChoice("0", "No learning record linked")] + [
        SelectChoice(str(r.id), f"{r.completion_date.isoformat()} — {r.topic} ({r.subject})")
        for r in ctx["all_learning_records"][:40]
    ]

    if form.validate_on_submit():
        try:
            record_skill_assessment(
                current_user.id,
                skill.id,
                assessed_level=form.assessed_level.data,
                assessed_date=form.assessed_date.data,
                goal_id=form.goal_id.data or None,
                learning_record_id=form.learning_record_id.data or None,
                evidence_summary=form.evidence_summary.data,
                strengths_note=form.strengths_note.data,
                next_gap_note=form.next_gap_note.data,
            )
            flash("Skill proficiency assessment recorded from your evidence.", "success")
            return redirect(url_for("goals.skill_detail_view", skill_id=skill.id))
        except GoalNotFoundError:
            abort(404)
        except GoalServiceError as exc:
            flash(str(exc), "warning")

    status_code = 400 if request.method == "POST" else 200
    return render_template("goals/skill_detail.html", form=form, **ctx), status_code


@goals_bp.get("/<int:goal_id>")
@login_required
def detail_view(goal_id: int):
    """Display a goal workspace with milestone progress and connected ecosystem items."""
    try:
        ctx = get_goal_detail_context(current_user.id, goal_id)
    except GoalNotFoundError:
        abort(404)

    milestone_form = GoalMilestoneForm()
    return render_template(
        "goals/detail.html",
        milestone_form=milestone_form,
        goal_statuses=GOAL_STATUSES,
        **ctx,
    )


@goals_bp.route("/<int:goal_id>/edit", methods=["GET", "POST"])
@login_required
def edit_view(goal_id: int):
    """Edit an existing goal without altering historical milestones or activity records."""
    try:
        goal = get_goal_for_user(current_user.id, goal_id)
    except GoalNotFoundError:
        abort(404)

    form = GoalForm(obj=goal)
    _populate_goal_form_choices(form, current_user.id)
    if request.method == "GET":
        form.identity_id.data = goal.identity_id or 0
        form.habit_ids.data = [h.id for h in goal.habits]
        form.skill_ids.data = [s.id for s in goal.skills]

    if form.validate_on_submit():
        try:
            update_goal(
                current_user.id,
                goal.id,
                title=form.title.data,
                description=form.description.data,
                motivation=form.why_it_matters.data,
                identity_id=form.identity_id.data or None,
                category=form.category.data,
                horizon=form.horizon.data,
                start_date=form.start_date.data,
                target_date=form.target_date.data,
                priority=form.priority.data,
                status=form.status.data,
                measurable_outcomes=form.measurable_outcomes.data,
                habit_ids=form.habit_ids.data,
                skill_ids=form.skill_ids.data,
            )
            flash("Goal updated.", "success")
            return redirect(url_for("goals.detail_view", goal_id=goal.id))
        except GoalNotFoundError:
            abort(404)
        except GoalServiceError as exc:
            flash(str(exc), "warning")

    status_code = 400 if request.method == "POST" else 200
    return render_template("goals/form.html", form=form, mode="edit", goal=goal), status_code


@goals_bp.post("/<int:goal_id>/status")
@login_required
def status_view(goal_id: int):
    """Change a goal's lifecycle status."""
    new_status = request.form.get("status", "").strip()
    try:
        change_goal_status(current_user.id, goal_id, status=new_status)
        flash("Goal status updated.", "success")
    except GoalNotFoundError:
        abort(404)
    except GoalServiceError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/delete")
@login_required
def delete_view(goal_id: int):
    """Delete a goal owned by the current user."""
    try:
        delete_goal(current_user.id, goal_id)
    except GoalNotFoundError:
        abort(404)
    flash("Goal deleted.", "info")
    return redirect(url_for("goals.list_view"))


@goals_bp.post("/<int:goal_id>/milestones")
@login_required
def add_milestone_view(goal_id: int):
    """Add an ordered milestone to a goal."""
    try:
        get_goal_for_user(current_user.id, goal_id)
    except GoalNotFoundError:
        abort(404)

    form = GoalMilestoneForm()
    if form.validate_on_submit():
        try:
            add_milestone(
                current_user.id,
                goal_id,
                title=form.title.data,
                description=form.description.data,
                target_date=form.target_date.data,
            )
            flash("Milestone added.", "success")
        except GoalNotFoundError:
            abort(404)
        except GoalServiceError as exc:
            flash(str(exc), "warning")
    else:
        flash("Provide a valid milestone title (at least 2 characters).", "warning")
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/milestones/<int:milestone_id>/toggle")
@login_required
def toggle_milestone_view(goal_id: int, milestone_id: int):
    """Toggle completion of a milestone with optional concrete evidence note."""
    evidence_note = request.form.get("evidence_note")
    try:
        m = toggle_milestone(
            current_user.id,
            goal_id,
            milestone_id,
            evidence_note=evidence_note,
        )
        flash(
            f"Milestone '{m.title}' marked {'completed' if m.is_completed else 'incomplete'}.",
            "success",
        )
    except GoalNotFoundError:
        abort(404)
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/milestones/<int:milestone_id>/reorder")
@login_required
def reorder_milestone_view(goal_id: int, milestone_id: int):
    """Move a milestone up or down within its goal."""
    direction = request.form.get("direction", "up").strip()
    try:
        reorder_milestone(current_user.id, goal_id, milestone_id, direction=direction)
    except GoalNotFoundError:
        abort(404)
    except GoalServiceError as exc:
        flash(str(exc), "warning")
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/milestones/<int:milestone_id>/delete")
@login_required
def delete_milestone_view(goal_id: int, milestone_id: int):
    """Delete a milestone from a goal."""
    try:
        delete_milestone(current_user.id, goal_id, milestone_id)
        flash("Milestone removed.", "info")
    except GoalNotFoundError:
        abort(404)
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/habits/link")
@login_required
def link_habit_view(goal_id: int):
    """Connect an existing habit to a goal."""
    habit_id = parse_positive_int(request.form.get("habit_id"))
    if not habit_id:
        flash("Select a habit to connect.", "warning")
        return redirect(url_for("goals.detail_view", goal_id=goal_id))
    try:
        link_habit_to_goal(current_user.id, goal_id, habit_id)
        flash("Habit connected to goal.", "success")
    except GoalNotFoundError:
        abort(404)
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/habits/<int:habit_id>/unlink")
@login_required
def unlink_habit_view(goal_id: int, habit_id: int):
    """Disconnect a habit from a goal."""
    try:
        unlink_habit_from_goal(current_user.id, goal_id, habit_id)
        flash("Habit disconnected from goal.", "info")
    except GoalNotFoundError:
        abort(404)
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/skills/link")
@login_required
def link_skill_view(goal_id: int):
    """Connect an existing skill to a goal."""
    skill_id = parse_positive_int(request.form.get("skill_id"))
    if not skill_id:
        flash("Select a skill to connect.", "warning")
        return redirect(url_for("goals.detail_view", goal_id=goal_id))
    try:
        link_skill_to_goal(current_user.id, goal_id, skill_id)
        flash("Skill connected to goal.", "success")
    except GoalNotFoundError:
        abort(404)
    return redirect(url_for("goals.detail_view", goal_id=goal_id))


@goals_bp.post("/<int:goal_id>/skills/<int:skill_id>/unlink")
@login_required
def unlink_skill_view(goal_id: int, skill_id: int):
    """Disconnect a skill from a goal."""
    try:
        unlink_skill_from_goal(current_user.id, goal_id, skill_id)
        flash("Skill disconnected from goal.", "info")
    except GoalNotFoundError:
        abort(404)
    return redirect(url_for("goals.detail_view", goal_id=goal_id))
