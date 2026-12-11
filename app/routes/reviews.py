"""Web routes for AI-assisted Weekly Reviews and Personal Development Coach."""

from __future__ import annotations

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.domain.constants import COACH_SUGGESTED_QUESTIONS
from app.forms.review_forms import (
    DEFAULT_AUTHORIZED_SCOPES,
    CoachQuestionForm,
    WeeklyReviewGenerateForm,
    WeeklyReviewNoteForm,
)
from app.services.timezone_service import local_today
from app.services.weekly_review_service import (
    ReviewNotFoundError,
    ReviewServiceError,
    ask_personal_coach,
    clear_coach_interactions,
    default_review_week_bounds,
    delete_coach_interaction,
    delete_weekly_review,
    generate_weekly_review,
    get_weekly_review_for_user,
    list_coach_interactions,
    list_weekly_reviews,
    mark_weekly_review_reviewed,
)

reviews_bp = Blueprint("reviews", __name__, url_prefix="/reviews")


def _ai_config_dict() -> dict:
    return {
        "FORGE_AI_API_URL": current_app.config.get("FORGE_AI_API_URL"),
        "FORGE_AI_API_KEY": current_app.config.get("FORGE_AI_API_KEY"),
        "FORGE_AI_MODEL": current_app.config.get("FORGE_AI_MODEL"),
    }


@reviews_bp.get("/")
@login_required
def index_view():
    """List saved Weekly Reviews and render the authorization-gated generator form."""
    today = local_today(current_user.timezone)
    week_start, week_end = default_review_week_bounds(today)
    form = WeeklyReviewGenerateForm(
        week_start_date=week_start,
        authorized_scopes=list(DEFAULT_AUTHORIZED_SCOPES),
    )
    reviews = list_weekly_reviews(current_user.id, limit=30)
    return render_template(
        "reviews/index.html",
        form=form,
        reviews=reviews,
        default_week_start=week_start,
        default_week_end=week_end,
    )


@reviews_bp.post("/generate")
@login_required
def generate_view():
    """Validate explicit authorization and generate a 7-section Weekly Review."""
    today = local_today(current_user.timezone)
    week_start, week_end = default_review_week_bounds(today)
    form = WeeklyReviewGenerateForm()

    if form.validate_on_submit():
        try:
            review = generate_weekly_review(
                current_user,
                week_start=form.week_start_date.data,
                authorized_scopes=form.authorized_scopes.data,
                consent_confirmed=bool(form.consent_confirmed.data),
                ai_config=_ai_config_dict(),
            )
            flash("Weekly review generated from your authorized records.", "success")
            return redirect(url_for("reviews.detail_view", review_id=review.id))
        except ReviewServiceError as exc:
            flash(str(exc), "warning")

    reviews = list_weekly_reviews(current_user.id, limit=30)
    return (
        render_template(
            "reviews/index.html",
            form=form,
            reviews=reviews,
            default_week_start=week_start,
            default_week_end=week_end,
        ),
        400,
    )


@reviews_bp.get("/<int:review_id>")
@login_required
def detail_view(review_id: int):
    """Inspect a saved Weekly Review, its snapshot evidence, and add user reflections."""
    try:
        review = get_weekly_review_for_user(current_user.id, review_id)
    except ReviewNotFoundError:
        abort(404)

    note_form = WeeklyReviewNoteForm(user_reflection_note=review.user_reflection_note or "")
    return render_template(
        "reviews/detail.html",
        review=review,
        report=review.report_data,
        snapshot=review.evidence_snapshot,
        note_form=note_form,
    )


@reviews_bp.post("/<int:review_id>/review")
@login_required
def mark_reviewed_view(review_id: int):
    """Mark an AI Weekly Review as reviewed by the user with optional personal notes."""
    try:
        review = get_weekly_review_for_user(current_user.id, review_id)
    except ReviewNotFoundError:
        abort(404)

    note_form = WeeklyReviewNoteForm()
    if note_form.validate_on_submit():
        mark_weekly_review_reviewed(
            current_user.id,
            review.id,
            user_reflection_note=note_form.user_reflection_note.data,
        )
        flash("Review notes saved and marked as reviewed.", "success")
        return redirect(url_for("reviews.detail_view", review_id=review.id))

    return (
        render_template(
            "reviews/detail.html",
            review=review,
            report=review.report_data,
            snapshot=review.evidence_snapshot,
            note_form=note_form,
        ),
        400,
    )


@reviews_bp.post("/<int:review_id>/delete")
@login_required
def delete_view(review_id: int):
    """Permanently delete a Weekly Review owned by the current user."""
    try:
        delete_weekly_review(current_user.id, review_id)
    except ReviewNotFoundError:
        abort(404)
    flash("Weekly review deleted.", "info")
    return redirect(url_for("reviews.index_view"))


@reviews_bp.route("/coach", methods=["GET", "POST"])
@login_required
def coach_view():
    """Reflective Personal Development Coach Q&A grounded in authorized data."""
    form = CoachQuestionForm(authorized_scopes=list(DEFAULT_AUTHORIZED_SCOPES))
    if request.method == "GET":
        prefill_q = request.args.get("q", "").strip()
        if prefill_q:
            form.question.data = prefill_q[:1000]

    if form.validate_on_submit():
        try:
            ask_personal_coach(
                current_user,
                question=form.question.data,
                authorized_scopes=form.authorized_scopes.data,
                consent_confirmed=bool(form.consent_confirmed.data),
                lookback_days=form.lookback_days.data,
                ai_config=_ai_config_dict(),
            )
            flash("Reflective coach response added from your authorized history.", "success")
            return redirect(url_for("reviews.coach_view"))
        except ReviewServiceError as exc:
            flash(str(exc), "warning")

    interactions = list_coach_interactions(current_user.id, limit=30)
    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "reviews/coach.html",
            form=form,
            interactions=interactions,
            suggested_questions=COACH_SUGGESTED_QUESTIONS,
        ),
        status_code,
    )


@reviews_bp.post("/coach/<int:interaction_id>/delete")
@login_required
def delete_interaction_view(interaction_id: int):
    """Delete a single Coach Q&A interaction owned by the current user."""
    try:
        delete_coach_interaction(current_user.id, interaction_id)
    except ReviewNotFoundError:
        abort(404)
    flash("Coach entry deleted.", "info")
    return redirect(url_for("reviews.coach_view"))


@reviews_bp.post("/coach/clear")
@login_required
def clear_interactions_view():
    """Clear all Coach Q&A history for the current user."""
    removed = clear_coach_interactions(current_user.id)
    flash(f"Cleared {removed} coach interaction(s).", "info")
    return redirect(url_for("reviews.coach_view"))
