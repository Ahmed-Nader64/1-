"""Personal Commitment & Self-Trust web routes."""

from __future__ import annotations

from datetime import timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from wtforms.fields.choices import SelectChoice

from app.domain.constants import (
    COMMITMENT_PERIODS,
    COMMITMENT_STATUSES,
    OBSTACLE_TAGS,
    suggest_commitment_adjustment,
)
from app.extensions import db
from app.forms.commitment_forms import (
    CancelCommitmentForm,
    CommitmentForm,
    CommitmentRecoveryForm,
    ExcuseCommitmentForm,
    FulfillCommitmentForm,
    RescheduleCommitmentForm,
)
from app.models.goal import Goal
from app.services.commitment_service import (
    CommitmentNotFoundError,
    CommitmentServiceError,
    cancel_commitment,
    complete_recovery_action,
    compute_self_trust_analytics,
    count_commitments_by_status,
    create_commitment,
    excuse_commitment,
    fulfill_commitment,
    get_commitment_for_user,
    list_commitments,
    mark_commitment_missed,
    reschedule_commitment,
    submit_commitment_recovery,
    update_commitment,
)
from app.services.habit_service import list_habits
from app.services.identity_service import list_identities
from app.services.task_service import list_tasks
from app.services.timezone_service import local_today

commitments_bp = Blueprint("commitments", __name__)


def _populate_commitment_choices(form: CommitmentForm, user_id: int, reference_date) -> None:
    identities = list_identities(user_id, view="active")
    form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
        SelectChoice(str(i.id), i.name) for i in identities
    ]

    habits = list_habits(user_id, view="active")
    form.habit_id.choices = [SelectChoice("0", "No habit linked")] + [
        SelectChoice(str(h.id), h.title) for h in habits
    ]

    tasks = list_tasks(user_id, view="all", reference_date=reference_date)
    form.task_id.choices = [SelectChoice("0", "No task linked")] + [
        SelectChoice(str(t.id), t.title) for t in tasks if t.status != "cancelled"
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


@commitments_bp.get("/commitments/")
@login_required
def list_view():
    """List personal commitments by status view with optional identity filter."""
    view = request.args.get("view", "active")
    if view not in (*COMMITMENT_STATUSES, "all"):
        view = "active"

    raw_identity = request.args.get("identity_id", "")
    identity_id = int(raw_identity) if raw_identity.isdigit() else None

    commitments = list_commitments(current_user.id, view=view, identity_id=identity_id)
    counts = count_commitments_by_status(current_user.id)
    identities = list_identities(current_user.id, view="all")
    today = local_today(current_user.timezone)

    return render_template(
        "commitments/list.html",
        commitments=commitments,
        counts=counts,
        view=view,
        identities=identities,
        selected_identity_id=identity_id,
        local_today=today,
    )


@commitments_bp.route("/commitments/new", methods=["GET", "POST"])
@login_required
def create_view():
    """Create a realistic personal commitment."""
    today = local_today(current_user.timezone)
    form = CommitmentForm(due_date=today + timedelta(days=3))
    _populate_commitment_choices(form, current_user.id, today)

    if form.validate_on_submit():
        try:
            commitment = create_commitment(
                current_user.id,
                title=form.title.data,
                description=form.description.data,
                success_criteria=form.success_criteria.data,
                minimum_effort=form.minimum_effort.data,
                frequency=form.frequency.data,
                due_date=form.due_date.data,
                identity_id=form.identity_id.data or None,
                habit_id=form.habit_id.data or None,
                task_id=form.task_id.data or None,
                goal_id=form.goal_id.data or None,
            )
        except CommitmentNotFoundError:
            abort(404)
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return render_template("commitments/form.html", form=form, mode="create"), 400

        flash(f"Commitment created: {commitment.title}", "success")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment.id))

    return render_template("commitments/form.html", form=form, mode="create")


@commitments_bp.get("/commitments/<int:commitment_id>")
@login_required
def detail_view(commitment_id: int):
    """Display commitment details, actions, and recovery protocol record."""
    try:
        commitment = get_commitment_for_user(current_user.id, commitment_id)
    except CommitmentNotFoundError:
        abort(404)

    fulfill_form = FulfillCommitmentForm(prefix="fulfill")
    cancel_form = CancelCommitmentForm(prefix="cancel")
    excuse_form = ExcuseCommitmentForm(prefix="excuse")
    today = local_today(current_user.timezone)

    return render_template(
        "commitments/detail.html",
        commitment=commitment,
        fulfill_form=fulfill_form,
        cancel_form=cancel_form,
        excuse_form=excuse_form,
        local_today=today,
    )


@commitments_bp.route("/commitments/<int:commitment_id>/edit", methods=["GET", "POST"])
@login_required
def edit_view(commitment_id: int):
    """Edit an active commitment."""
    try:
        commitment = get_commitment_for_user(current_user.id, commitment_id)
    except CommitmentNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    form = CommitmentForm(obj=commitment)
    _populate_commitment_choices(form, current_user.id, today)
    if request.method == "GET":
        form.identity_id.data = commitment.identity_id or 0
        form.habit_id.data = commitment.habit_id or 0
        form.task_id.data = commitment.task_id or 0
        form.goal_id.data = commitment.goal_id or 0

    if form.validate_on_submit():
        try:
            update_commitment(
                current_user.id,
                commitment.id,
                title=form.title.data,
                description=form.description.data,
                success_criteria=form.success_criteria.data,
                minimum_effort=form.minimum_effort.data,
                frequency=form.frequency.data,
                due_date=form.due_date.data,
                identity_id=form.identity_id.data or None,
                habit_id=form.habit_id.data or None,
                task_id=form.task_id.data or None,
                goal_id=form.goal_id.data or None,
            )
        except CommitmentNotFoundError:
            abort(404)
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return (
                render_template(
                    "commitments/form.html",
                    form=form,
                    mode="edit",
                    commitment=commitment,
                ),
                400,
            )

        flash("Commitment updated.", "success")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment.id))

    return render_template(
        "commitments/form.html",
        form=form,
        mode="edit",
        commitment=commitment,
    )


@commitments_bp.post("/commitments/<int:commitment_id>/fulfill")
@login_required
def fulfill_view(commitment_id: int):
    """Mark an active commitment fulfilled."""
    form = FulfillCommitmentForm(prefix="fulfill")
    today = local_today(current_user.timezone)
    if form.validate_on_submit():
        try:
            commitment = fulfill_commitment(
                current_user.id,
                commitment_id,
                outcome_note=form.outcome_note.data,
                fulfillment_date=today,
                add_to_evidence=form.add_to_evidence.data,
            )
        except CommitmentNotFoundError:
            abort(404)
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))

        flash(f"Fulfilled '{commitment.title}'. Concrete proof of follow-through recorded.", "success")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment.id))

    flash("Unable to mark commitment fulfilled.", "warning")
    return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))


@commitments_bp.route("/commitments/<int:commitment_id>/reschedule", methods=["GET", "POST"])
@login_required
def reschedule_view(commitment_id: int):
    """Reschedule or resize an active commitment cleanly."""
    try:
        commitment = get_commitment_for_user(current_user.id, commitment_id)
    except CommitmentNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    form = RescheduleCommitmentForm(
        new_due_date=max(today + timedelta(days=2), commitment.due_date + timedelta(days=2)),
        adjusted_title=commitment.title,
        adjusted_success_criteria=commitment.success_criteria,
        adjusted_minimum_effort=commitment.minimum_effort or "",
    )

    if form.validate_on_submit():
        try:
            _, replacement = reschedule_commitment(
                current_user.id,
                commitment.id,
                new_due_date=form.new_due_date.data,
                reason=form.reason.data,
                adjusted_title=form.adjusted_title.data,
                adjusted_minimum_effort=form.adjusted_minimum_effort.data,
                adjusted_success_criteria=form.adjusted_success_criteria.data,
            )
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return render_template("commitments/reschedule.html", commitment=commitment, form=form), 400

        flash(
            f"Commitment rescheduled cleanly to {replacement.due_date.strftime('%b %d, %Y')}.",
            "info",
        )
        return redirect(url_for("commitments.detail_view", commitment_id=replacement.id))

    return render_template("commitments/reschedule.html", commitment=commitment, form=form)


@commitments_bp.post("/commitments/<int:commitment_id>/cancel")
@login_required
def cancel_view(commitment_id: int):
    """Cancel an active commitment intentionally (not counted as a failure)."""
    form = CancelCommitmentForm(prefix="cancel")
    if form.validate_on_submit():
        try:
            commitment = cancel_commitment(
                current_user.id,
                commitment_id,
                reason=form.reason.data,
            )
        except CommitmentNotFoundError:
            abort(404)
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))

        flash(f"Cancelled '{commitment.title}'. Cancelled commitments are not counted as failures.", "info")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment.id))

    return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))


@commitments_bp.post("/commitments/<int:commitment_id>/excuse")
@login_required
def excuse_view(commitment_id: int):
    """Mark a commitment as a legitimate exception (excluded from failure counts)."""
    form = ExcuseCommitmentForm(prefix="excuse")
    if form.validate_on_submit():
        try:
            commitment = excuse_commitment(
                current_user.id,
                commitment_id,
                reason=form.reason.data,
                obstacle_tag=form.obstacle_tag.data,
            )
        except CommitmentNotFoundError:
            abort(404)
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))

        flash("Recorded as a legitimate exception (excluded from failure counts).", "info")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment.id))

    flash("Please provide a brief reason for the exception.", "warning")
    return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))


@commitments_bp.post("/commitments/<int:commitment_id>/miss")
@login_required
def mark_missed_view(commitment_id: int):
    """Mark an active commitment missed and open the 5-step Recovery Protocol."""
    try:
        commitment = mark_commitment_missed(current_user.id, commitment_id)
    except CommitmentNotFoundError:
        abort(404)
    except CommitmentServiceError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))

    return redirect(url_for("commitments.recover_view", commitment_id=commitment.id))


@commitments_bp.route("/commitments/<int:commitment_id>/recover", methods=["GET", "POST"])
@login_required
def recover_view(commitment_id: int):
    """5-Step Non-Punitive Recovery Protocol after a missed commitment."""
    try:
        commitment = get_commitment_for_user(current_user.id, commitment_id)
    except CommitmentNotFoundError:
        abort(404)

    today = local_today(current_user.timezone)
    existing = commitment.recovery
    form = CommitmentRecoveryForm(
        what_happened=existing.what_happened if existing else (commitment.miss_reason or ""),
        obstacle_tag=existing.obstacle_tag if existing else (commitment.obstacle_tag or "over_scoped"),
        was_unrealistic=existing.was_unrealistic if existing else False,
        is_legitimate_exception=existing.is_legitimate_exception if existing else commitment.is_legitimate_exception,
        recovery_action=existing.recovery_action if existing else (commitment.minimum_effort or ""),
        adjusted_title=f"Adjusted: {commitment.title}",
        adjusted_due_date=today + timedelta(days=3),
        adjusted_minimum_effort=commitment.minimum_effort or "",
    )

    if form.validate_on_submit():
        try:
            submit_commitment_recovery(
                current_user.id,
                commitment.id,
                what_happened=form.what_happened.data,
                obstacle_tag=form.obstacle_tag.data,
                was_unrealistic=form.was_unrealistic.data,
                is_legitimate_exception=form.is_legitimate_exception.data,
                recovery_action=form.recovery_action.data,
                create_adjusted_commitment=form.create_adjusted_commitment.data,
                adjusted_title=form.adjusted_title.data,
                adjusted_due_date=form.adjusted_due_date.data,
                adjusted_minimum_effort=form.adjusted_minimum_effort.data,
                create_recovery_task=form.create_recovery_task.data,
                reference_date=today,
            )
        except CommitmentServiceError as exc:
            flash(str(exc), "warning")
            return (
                render_template(
                    "commitments/recover.html",
                    commitment=commitment,
                    form=form,
                    obstacle_suggestions={
                        slug: suggest_commitment_adjustment(
                            obstacle_tag=slug,
                            was_unrealistic=False,
                            minimum_effort=commitment.minimum_effort,
                        )
                        for slug, _ in OBSTACLE_TAGS
                    },
                    unrealistic_suggestion=suggest_commitment_adjustment(
                        obstacle_tag="over_scoped",
                        was_unrealistic=True,
                        minimum_effort=commitment.minimum_effort,
                    ),
                ),
                400,
            )

        flash("Recovery plan saved. Focus on your one next step.", "success")
        return redirect(url_for("commitments.detail_view", commitment_id=commitment.id))

    obstacle_suggestions = {
        slug: suggest_commitment_adjustment(
            obstacle_tag=slug,
            was_unrealistic=False,
            minimum_effort=commitment.minimum_effort,
        )
        for slug, _ in OBSTACLE_TAGS
    }
    unrealistic_suggestion = suggest_commitment_adjustment(
        obstacle_tag="over_scoped",
        was_unrealistic=True,
        minimum_effort=commitment.minimum_effort,
    )

    return render_template(
        "commitments/recover.html",
        commitment=commitment,
        form=form,
        obstacle_suggestions=obstacle_suggestions,
        unrealistic_suggestion=unrealistic_suggestion,
    )


@commitments_bp.post("/commitments/<int:commitment_id>/recovery/complete")
@login_required
def complete_recovery_view(commitment_id: int):
    """Complete a recovery action and record behavioral recovery evidence."""
    today = local_today(current_user.timezone)
    try:
        complete_recovery_action(
            current_user.id,
            commitment_id,
            completion_date=today,
        )
    except CommitmentNotFoundError:
        abort(404)

    flash("Recovery action completed. Stepping back up builds durable resilience.", "success")
    return redirect(url_for("commitments.detail_view", commitment_id=commitment_id))


@commitments_bp.get("/self-trust")
@login_required
def self_trust_view():
    """Display transparent behavioral consistency analytics and historical fulfillment evidence."""
    period = request.args.get("period", "30d")
    if period not in COMMITMENT_PERIODS:
        period = "30d"

    today = local_today(current_user.timezone)
    analytics = compute_self_trust_analytics(
        current_user.id,
        period=period,
        reference_date=today,
    )
    return render_template(
        "commitments/self_trust.html",
        analytics=analytics,
        periods=COMMITMENT_PERIODS,
    )
