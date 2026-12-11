"""Web routes for the lightweight Personal Knowledge Management repository."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import select
from wtforms.fields.choices import SelectChoice

from app.domain.constants import FOCUS_SESSION_TYPE_LABELS
from app.extensions import db
from app.forms.knowledge_forms import LearningRecordForm
from app.models.focus_session import FocusSession
from app.models.goal import Goal
from app.services.focus_service import FocusNotFoundError, get_focus_session_for_user
from app.services.habit_service import list_habits
from app.services.identity_service import list_identities
from app.services.knowledge_service import (
    KnowledgeNotFoundError,
    KnowledgeServiceError,
    create_learning_record,
    delete_learning_record,
    get_learning_activity_summary,
    get_learning_record_for_user,
    list_learning_records,
    update_learning_record,
)
from app.services.timezone_service import local_today
from app.utils.inputs import parse_positive_int

knowledge_bp = Blueprint("knowledge", __name__, url_prefix="/knowledge")


def _populate_record_choices(form: LearningRecordForm, user_id: int) -> None:
    identities = list_identities(user_id, view="all")
    habits = list_habits(user_id, view="all")
    goals = list(
        db.session.scalars(
            select(Goal)
            .where(Goal.user_id == user_id)
            .order_by(Goal.status.asc(), Goal.title.asc())
        ).all()
    )
    sessions = list(
        db.session.scalars(
            select(FocusSession)
            .where(FocusSession.user_id == user_id, FocusSession.status != "in_progress")
            .order_by(FocusSession.session_date.desc(), FocusSession.id.desc())
            .limit(40)
        ).all()
    )

    form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
        SelectChoice(str(i.id), i.name) for i in identities
    ]
    form.goal_id.choices = [SelectChoice("0", "No goal linked")] + [
        SelectChoice(str(g.id), g.title) for g in goals
    ]
    form.habit_id.choices = [SelectChoice("0", "No habit linked")] + [
        SelectChoice(str(h.id), h.title) for h in habits
    ]
    form.focus_session_id.choices = [SelectChoice("0", "No focus session linked")] + [
        SelectChoice(
            str(s.id),
            f"{s.session_date.isoformat()} — {FOCUS_SESSION_TYPE_LABELS.get(s.session_type, s.session_type)} ({s.actual_minutes}m)"
            + (f": {s.intention_note[:40]}" if s.intention_note else ""),
        )
        for s in sessions
    ]


@knowledge_bp.get("/")
@login_required
def list_view():
    """List personal learning records with filters and learning activity summary."""
    today = local_today(current_user.timezone)
    subject = request.args.get("subject", "").strip() or None
    skill = request.args.get("skill", "").strip() or None
    query = request.args.get("q", "").strip() or None
    identity_id = parse_positive_int(request.args.get("identity_id"))
    goal_id = parse_positive_int(request.args.get("goal_id"))
    habit_id = parse_positive_int(request.args.get("habit_id"))

    records = list_learning_records(
        current_user.id,
        subject=subject,
        skill=skill,
        identity_id=identity_id,
        goal_id=goal_id,
        habit_id=habit_id,
        query=query,
    )
    summary = get_learning_activity_summary(current_user.id, today_date=today)
    identities = list_identities(current_user.id, view="all")
    habits = list_habits(current_user.id, view="all")
    goals = list(
        db.session.scalars(
            select(Goal).where(Goal.user_id == current_user.id).order_by(Goal.title.asc())
        ).all()
    )

    return render_template(
        "knowledge/list.html",
        records=records,
        summary=summary,
        identities=identities,
        goals=goals,
        habits=habits,
        filters={
            "subject": subject or "",
            "skill": skill or "",
            "q": query or "",
            "identity_id": identity_id or 0,
            "goal_id": goal_id or 0,
            "habit_id": habit_id or 0,
        },
    )


@knowledge_bp.route("/new", methods=["GET", "POST"])
@login_required
def create_view():
    """Create a new learning record, optionally pre-linked from a FocusSession."""
    today = local_today(current_user.timezone)
    form = LearningRecordForm(completion_date=today)
    _populate_record_choices(form, current_user.id)

    if request.method == "GET":
        focus_session_id = parse_positive_int(request.args.get("focus_session_id"))
        if focus_session_id:
            try:
                focus_sess = get_focus_session_for_user(current_user.id, focus_session_id)
                form.focus_session_id.data = focus_sess.id
                if focus_sess.identity_id:
                    form.identity_id.data = focus_sess.identity_id
                if focus_sess.goal_id:
                    form.goal_id.data = focus_sess.goal_id
                if focus_sess.habit_id:
                    form.habit_id.data = focus_sess.habit_id
                if focus_sess.intention_note and not form.topic.data:
                    form.topic.data = focus_sess.intention_note
                if focus_sess.outcome_note and not form.notes.data:
                    form.notes.data = focus_sess.outcome_note
                form.completion_date.data = focus_sess.session_date
            except FocusNotFoundError:
                abort(404)

    if form.validate_on_submit():
        try:
            record = create_learning_record(
                current_user.id,
                subject=form.subject.data,
                topic=form.topic.data,
                completion_date=form.completion_date.data,
                learning_source=form.learning_source.data,
                notes=form.notes.data,
                key_takeaways=form.key_takeaways.data,
                questions=form.questions.data,
                practical_applications=form.practical_applications.data,
                related_skills=form.related_skills.data,
                identity_id=form.identity_id.data or None,
                goal_id=form.goal_id.data or None,
                habit_id=form.habit_id.data or None,
                focus_session_id=form.focus_session_id.data or None,
            )
            flash("Learning record saved.", "success")
            return redirect(url_for("knowledge.detail_view", record_id=record.id))
        except KnowledgeNotFoundError:
            abort(404)
        except KnowledgeServiceError as exc:
            flash(str(exc), "warning")

    status_code = 400 if request.method == "POST" else 200
    return render_template("knowledge/form.html", form=form, mode="create", record=None), status_code


@knowledge_bp.get("/<int:record_id>")
@login_required
def detail_view(record_id: int):
    """Display a single learning record with its takeaways, questions, and behavioral chain."""
    try:
        record = get_learning_record_for_user(current_user.id, record_id)
    except KnowledgeNotFoundError:
        abort(404)
    return render_template("knowledge/detail.html", record=record)


@knowledge_bp.route("/<int:record_id>/edit", methods=["GET", "POST"])
@login_required
def edit_view(record_id: int):
    """Edit an existing learning record owned by the current user."""
    try:
        record = get_learning_record_for_user(current_user.id, record_id)
    except KnowledgeNotFoundError:
        abort(404)

    form = LearningRecordForm(obj=record)
    _populate_record_choices(form, current_user.id)
    if request.method == "GET":
        form.identity_id.data = record.identity_id or 0
        form.goal_id.data = record.goal_id or 0
        form.habit_id.data = record.habit_id or 0
        form.focus_session_id.data = record.focus_session_id or 0

    if form.validate_on_submit():
        try:
            update_learning_record(
                current_user.id,
                record.id,
                subject=form.subject.data,
                topic=form.topic.data,
                completion_date=form.completion_date.data,
                learning_source=form.learning_source.data,
                notes=form.notes.data,
                key_takeaways=form.key_takeaways.data,
                questions=form.questions.data,
                practical_applications=form.practical_applications.data,
                related_skills=form.related_skills.data,
                identity_id=form.identity_id.data or None,
                goal_id=form.goal_id.data or None,
                habit_id=form.habit_id.data or None,
                focus_session_id=form.focus_session_id.data or None,
            )
            flash("Learning record updated.", "success")
            return redirect(url_for("knowledge.detail_view", record_id=record.id))
        except KnowledgeNotFoundError:
            abort(404)
        except KnowledgeServiceError as exc:
            flash(str(exc), "warning")

    status_code = 400 if request.method == "POST" else 200
    return render_template("knowledge/form.html", form=form, mode="edit", record=record), status_code


@knowledge_bp.post("/<int:record_id>/delete")
@login_required
def delete_view(record_id: int):
    """Delete a learning record owned by the current user."""
    try:
        delete_learning_record(current_user.id, record_id)
    except KnowledgeNotFoundError:
        abort(404)
    flash("Learning record removed.", "info")
    return redirect(url_for("knowledge.list_view"))
