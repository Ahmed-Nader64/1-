"""Identity Management web routes."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from wtforms.fields.choices import SelectChoice

from app.domain.constants import (
    IDENTITY_CATEGORIES,
    IDENTITY_CATEGORY_LABELS,
    IDENTITY_EXAMPLES,
)
from app.forms.identity_forms import (
    ConnectNewHabitForm,
    IdentityEvidenceForm,
    IdentityForm,
    LinkExistingHabitForm,
)
from app.services.identity_service import (
    IdentityNotFoundError,
    IdentityServiceError,
    add_identity_evidence,
    archive_identity,
    connect_existing_habit,
    count_identities_by_view,
    create_and_connect_habit,
    create_identity,
    delete_identity_evidence,
    disconnect_habit,
    get_identity_for_user,
    get_identity_summary_stats,
    list_identities,
    list_linkable_habits,
    restore_identity,
    update_identity,
)
from app.services.timezone_service import local_today

identities_bp = Blueprint("identities", __name__, url_prefix="/identities")


def _build_detail_forms(identity, linkable_habits):
    new_habit_form = ConnectNewHabitForm(prefix="new_habit")
    link_habit_form = LinkExistingHabitForm(prefix="link_habit")
    link_habit_form.habit_id.choices = [
        SelectChoice(str(h.id), h.title) for h in linkable_habits
    ]

    evidence_form = IdentityEvidenceForm(
        prefix="ev",
        evidence_date=local_today(current_user.timezone),
    )
    evidence_form.habit_id.choices = [SelectChoice("0", "None / General action")] + [
        SelectChoice(str(h.id), h.title) for h in identity.habits
    ]
    return new_habit_form, link_habit_form, evidence_form


@identities_bp.get("/")
@login_required
def list_view():
    """List desired identities with lifecycle view and category filters."""
    view = request.args.get("view", "active")
    if view not in ("active", "archived", "all"):
        view = "active"
    selected_category = request.args.get("category", "")
    if selected_category not in IDENTITY_CATEGORY_LABELS:
        selected_category = ""

    identities = list_identities(
        current_user.id,
        view=view,
        category=selected_category or None,
    )
    counts = count_identities_by_view(current_user.id)
    today = local_today(current_user.timezone)
    stats_by_id = {
        identity.id: get_identity_summary_stats(identity, reference_date=today)
        for identity in identities
    }

    return render_template(
        "identities/list.html",
        identities=identities,
        counts=counts,
        view=view,
        selected_category=selected_category,
        categories=IDENTITY_CATEGORIES,
        stats_by_id=stats_by_id,
    )


@identities_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_view():
    """Create a new desired identity."""
    form = IdentityForm()
    if form.validate_on_submit():
        try:
            identity = create_identity(
                current_user.id,
                name=form.name.data,
                description=form.description.data,
                why_it_matters=form.why_it_matters.data,
                who_it_serves=form.who_it_serves.data,
                category=form.category.data,
                status=form.status.data,
                supporting_behaviors=form.supporting_behaviors.data,
                color_hex=form.color_hex.data,
            )
        except IdentityServiceError as exc:
            flash(str(exc), "warning")
            return (
                render_template(
                    "identities/form.html",
                    form=form,
                    mode="create",
                    examples=IDENTITY_EXAMPLES,
                ),
                400,
            )

        flash(f"Added desired identity: {identity.name}", "success")
        return redirect(url_for("identities.detail_view", identity_id=identity.id))

    return render_template(
        "identities/form.html",
        form=form,
        mode="create",
        examples=IDENTITY_EXAMPLES,
    )


@identities_bp.get("/<int:identity_id>")
@login_required
def detail_view(identity_id: int):
    """Display an identity's details, connected habits, and behavioral evidence ledger."""
    try:
        identity = get_identity_for_user(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)

    linkable_habits = list_linkable_habits(current_user.id, identity.id)
    new_habit_form, link_habit_form, evidence_form = _build_detail_forms(
        identity,
        linkable_habits,
    )
    today = local_today(current_user.timezone)
    stats = get_identity_summary_stats(identity, reference_date=today)

    return render_template(
        "identities/detail.html",
        identity=identity,
        stats=stats,
        linkable_habits=linkable_habits,
        new_habit_form=new_habit_form,
        link_habit_form=link_habit_form,
        evidence_form=evidence_form,
    )


@identities_bp.route("/<int:identity_id>/edit", methods=["GET", "POST"])
@login_required
def edit_view(identity_id: int):
    """Edit and evolve an existing identity."""
    try:
        identity = get_identity_for_user(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)

    form = IdentityForm(obj=identity)
    if identity.status == "archived":
        form.status.choices = [
            SelectChoice("active", "Active — Practicing now"),
            SelectChoice("evolving", "Evolving — Reframing or adjusting"),
            SelectChoice("archived", "Archived — Set aside for now"),
        ]

    if form.validate_on_submit():
        try:
            updated = update_identity(
                current_user.id,
                identity.id,
                name=form.name.data,
                description=form.description.data,
                why_it_matters=form.why_it_matters.data,
                who_it_serves=form.who_it_serves.data,
                category=form.category.data,
                status=form.status.data,
                supporting_behaviors=form.supporting_behaviors.data,
                color_hex=form.color_hex.data,
            )
        except IdentityServiceError as exc:
            flash(str(exc), "warning")
            return (
                render_template(
                    "identities/form.html",
                    form=form,
                    mode="edit",
                    identity=identity,
                    examples=[],
                ),
                400,
            )

        flash("Identity updated.", "success")
        return redirect(url_for("identities.detail_view", identity_id=updated.id))

    return render_template(
        "identities/form.html",
        form=form,
        mode="edit",
        identity=identity,
        examples=[],
    )


@identities_bp.post("/<int:identity_id>/archive")
@login_required
def archive_view(identity_id: int):
    """Archive an identity while preserving its history and evidence."""
    try:
        identity = archive_identity(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)
    flash(f"Archived '{identity.name}'. Your recorded evidence remains preserved.", "info")
    return redirect(url_for("identities.list_view"))


@identities_bp.post("/<int:identity_id>/restore")
@login_required
def restore_view(identity_id: int):
    """Restore an archived identity to active status."""
    try:
        identity = restore_identity(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)
    flash(f"Restored '{identity.name}' to active identities.", "success")
    return redirect(url_for("identities.detail_view", identity_id=identity.id))


@identities_bp.post("/<int:identity_id>/habits/new")
@login_required
def connect_new_habit_view(identity_id: int):
    """Create a supporting habit and attach it to this identity."""
    try:
        identity = get_identity_for_user(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)

    linkable_habits = list_linkable_habits(current_user.id, identity.id)
    new_habit_form, link_habit_form, evidence_form = _build_detail_forms(
        identity,
        linkable_habits,
    )

    if new_habit_form.validate_on_submit():
        try:
            habit = create_and_connect_habit(
                current_user.id,
                identity.id,
                title=new_habit_form.title.data,
                minimum_version=new_habit_form.minimum_version.data,
                schedule_type=new_habit_form.schedule_type.data,
                cue_trigger=new_habit_form.cue_trigger.data,
                cue_location=new_habit_form.cue_location.data,
            )
            flash(f"Connected supporting habit: {habit.title}", "success")
            return redirect(url_for("identities.detail_view", identity_id=identity.id))
        except IdentityServiceError as exc:
            flash(str(exc), "warning")

    stats = get_identity_summary_stats(identity, reference_date=local_today(current_user.timezone))
    return (
        render_template(
            "identities/detail.html",
            identity=identity,
            stats=stats,
            linkable_habits=linkable_habits,
            new_habit_form=new_habit_form,
            link_habit_form=link_habit_form,
            evidence_form=evidence_form,
        ),
        400,
    )


@identities_bp.post("/<int:identity_id>/habits/link")
@login_required
def link_existing_habit_view(identity_id: int):
    """Link an existing user habit to this identity."""
    try:
        identity = get_identity_for_user(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)

    linkable_habits = list_linkable_habits(current_user.id, identity.id)
    new_habit_form, link_habit_form, evidence_form = _build_detail_forms(
        identity,
        linkable_habits,
    )

    if link_habit_form.validate_on_submit():
        try:
            habit = connect_existing_habit(
                current_user.id,
                identity.id,
                link_habit_form.habit_id.data,
            )
            flash(f"Connected '{habit.title}' to this identity.", "success")
            return redirect(url_for("identities.detail_view", identity_id=identity.id))
        except IdentityNotFoundError:
            abort(404)
        except IdentityServiceError as exc:
            flash(str(exc), "warning")

    stats = get_identity_summary_stats(identity, reference_date=local_today(current_user.timezone))
    return (
        render_template(
            "identities/detail.html",
            identity=identity,
            stats=stats,
            linkable_habits=linkable_habits,
            new_habit_form=new_habit_form,
            link_habit_form=link_habit_form,
            evidence_form=evidence_form,
        ),
        400,
    )


@identities_bp.post("/<int:identity_id>/habits/<int:habit_id>/disconnect")
@login_required
def disconnect_habit_view(identity_id: int, habit_id: int):
    """Disconnect a habit from this identity without deleting the habit."""
    try:
        habit = disconnect_habit(current_user.id, identity_id, habit_id)
    except IdentityNotFoundError:
        abort(404)
    flash(f"Disconnected '{habit.title}' from this identity.", "info")
    return redirect(url_for("identities.detail_view", identity_id=identity_id))


@identities_bp.post("/<int:identity_id>/evidence")
@login_required
def add_evidence_view(identity_id: int):
    """Record a concrete piece of evidence supporting this identity."""
    try:
        identity = get_identity_for_user(current_user.id, identity_id)
    except IdentityNotFoundError:
        abort(404)

    linkable_habits = list_linkable_habits(current_user.id, identity.id)
    new_habit_form, link_habit_form, evidence_form = _build_detail_forms(
        identity,
        linkable_habits,
    )

    if evidence_form.validate_on_submit():
        habit_id = evidence_form.habit_id.data or None
        try:
            add_identity_evidence(
                current_user.id,
                identity.id,
                summary=evidence_form.summary.data,
                evidence_date=evidence_form.evidence_date.data,
                habit_id=habit_id,
                note=evidence_form.note.data,
            )
            flash("Behavioral evidence recorded.", "success")
            return redirect(url_for("identities.detail_view", identity_id=identity.id))
        except IdentityNotFoundError:
            abort(404)
        except IdentityServiceError as exc:
            flash(str(exc), "warning")

    stats = get_identity_summary_stats(identity, reference_date=local_today(current_user.timezone))
    return (
        render_template(
            "identities/detail.html",
            identity=identity,
            stats=stats,
            linkable_habits=linkable_habits,
            new_habit_form=new_habit_form,
            link_habit_form=link_habit_form,
            evidence_form=evidence_form,
        ),
        400,
    )


@identities_bp.post("/<int:identity_id>/evidence/<int:evidence_id>/delete")
@login_required
def delete_evidence_view(identity_id: int, evidence_id: int):
    """Delete an evidence entry belonging to this user's identity."""
    try:
        delete_identity_evidence(current_user.id, identity_id, evidence_id)
    except IdentityNotFoundError:
        abort(404)
    flash("Evidence entry removed.", "info")
    return redirect(url_for("identities.detail_view", identity_id=identity_id))
