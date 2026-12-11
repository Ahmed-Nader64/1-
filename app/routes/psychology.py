"""Routes for the modular Psychological Development Engine (/growth/*)."""

from __future__ import annotations

from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from wtforms.fields.choices import SelectChoice

from app.domain.constants import (
    CHALLENGE_STATUSES,
    DISCOMFORT_CHALLENGE_EXAMPLES,
    INTENTION_STATUSES,
    SELF_EFFICACY_RECORD_TYPES,
)
from app.forms.psychology_forms import (
    DailyReflectionForm,
    DiscomfortChallengeForm,
    ImplementationIntentionForm,
    MeaningfulGoalForm,
    ResolveChallengeForm,
    SelfEfficacyForm,
)
from app.services.habit_service import list_habits
from app.services.identity_service import list_identities
from app.services.psychology import (
    REGISTERED_MODULES,
    PsychologyNotFoundError,
    PsychologyServiceError,
)
from app.services.psychology.daily_reflection import (
    get_reflection_for_date,
    list_recent_reflections,
    upsert_daily_reflection,
)
from app.services.psychology.discomfort_challenges import (
    create_challenge,
    list_challenges,
    resolve_challenge,
)
from app.services.psychology.identity_evidence import build_identity_evidence_feed
from app.services.psychology.implementation_intentions import (
    change_intention_status,
    create_intention,
    list_intentions,
    record_intention_used,
)
from app.services.psychology.motivation_support import (
    build_motivation_overview,
    complete_goal,
    create_meaningful_goal,
)
from app.services.psychology.self_efficacy import (
    compare_past_vs_current_performance,
    create_efficacy_record,
    delete_efficacy_record,
    list_efficacy_records,
)
from app.services.timezone_service import local_today

psychology_bp = Blueprint("psychology", __name__, url_prefix="/growth")


def _populate_identity_and_habit_choices(form, user_id: int) -> None:
    identities = list_identities(user_id, view="active")
    if hasattr(form, "identity_id"):
        form.identity_id.choices = [SelectChoice("0", "No identity linked")] + [
            SelectChoice(str(i.id), i.name) for i in identities
        ]
    if hasattr(form, "habit_id"):
        habits = list_habits(user_id, view="active")
        form.habit_id.choices = [SelectChoice("0", "No habit linked")] + [
            SelectChoice(str(h.id), h.title) for h in habits
        ]


@psychology_bp.get("/")
@login_required
def hub_view():
    """Modular overview hub of all registered psychological development tools."""
    today = local_today(current_user.timezone)
    evidence_feed = build_identity_evidence_feed(current_user.id, limit=5)
    comparison = compare_past_vs_current_performance(
        current_user.id,
        window_days=14,
        reference_date=today,
    )
    active_intentions = list_intentions(current_user.id, status="active")
    planned_challenges = list_challenges(current_user.id, status="planned")
    today_reflection = get_reflection_for_date(current_user.id, today)
    motivation = build_motivation_overview(current_user.id, reference_date=today)

    module_counts = {
        "identity_evidence": f"{evidence_feed['total_items']} evidence items",
        "self_efficacy": f"{len(list_efficacy_records(current_user.id, limit=100))} mastery records",
        "implementation_intentions": f"{len(active_intentions)} active plans",
        "discomfort_challenges": f"{len(planned_challenges)} planned",
        "daily_reflection": "Saved today" if today_reflection else "Open for today",
        "motivation_support": f"{len(motivation['active_goals'])} active goals",
    }

    return render_template(
        "psychology/hub.html",
        modules=REGISTERED_MODULES,
        module_counts=module_counts,
        comparison=comparison,
        local_today=today,
    )


@psychology_bp.get("/evidence")
@login_required
def evidence_view():
    """Feature 1: Unified Identity Evidence feed connecting habits, commitments, and actions."""
    raw_id = request.args.get("identity_id", "")
    identity_id = int(raw_id) if raw_id.isdigit() else None
    feed = build_identity_evidence_feed(current_user.id, identity_id=identity_id)
    return render_template("psychology/evidence.html", feed=feed)


@psychology_bp.route("/self-efficacy", methods=["GET", "POST"])
@login_required
def self_efficacy_view():
    """Feature 2: Self-Efficacy achievements, difficult tasks, and past-vs-current comparison."""
    today = local_today(current_user.timezone)
    form = SelfEfficacyForm(record_date=today)
    _populate_identity_and_habit_choices(form, current_user.id)

    if form.validate_on_submit():
        raw_diff = form.difficulty_faced.data
        diff_val = int(raw_diff) if raw_diff else None
        try:
            create_efficacy_record(
                current_user.id,
                title=form.title.data,
                record_date=form.record_date.data,
                record_type=form.record_type.data,
                difficulty_faced=diff_val,
                what_helped=form.what_helped.data,
                ability_growth_note=form.ability_growth_note.data,
                identity_id=form.identity_id.data or None,
                habit_id=form.habit_id.data or None,
                also_add_identity_evidence=form.also_add_identity_evidence.data,
            )
            flash("Mastery proof recorded.", "success")
            return redirect(url_for("psychology.self_efficacy_view"))
        except PsychologyNotFoundError:
            abort(404)
        except PsychologyServiceError as exc:
            flash(str(exc), "warning")

    record_type = request.args.get("type", "")
    if record_type not in SELF_EFFICACY_RECORD_TYPES:
        record_type = ""
    raw_window = request.args.get("window", "14")
    window_days = 30 if raw_window == "30" else 14

    records = list_efficacy_records(current_user.id, record_type=record_type or None)
    comparison = compare_past_vs_current_performance(
        current_user.id,
        window_days=window_days,
        reference_date=today,
    )

    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "psychology/self_efficacy.html",
            form=form,
            records=records,
            comparison=comparison,
            selected_type=record_type,
        ),
        status_code,
    )


@psychology_bp.post("/self-efficacy/<int:record_id>/delete")
@login_required
def delete_efficacy_view(record_id: int):
    """Remove a self-efficacy record owned by current_user."""
    try:
        delete_efficacy_record(current_user.id, record_id)
    except PsychologyNotFoundError:
        abort(404)
    flash("Record removed.", "info")
    return redirect(url_for("psychology.self_efficacy_view"))


@psychology_bp.route("/intentions", methods=["GET", "POST"])
@login_required
def intentions_view():
    """Feature 3: Implementation Intentions (When X occurs, I will do Y)."""
    form = ImplementationIntentionForm()
    _populate_identity_and_habit_choices(form, current_user.id)

    if form.validate_on_submit():
        try:
            create_intention(
                current_user.id,
                trigger_situation=form.trigger_situation.data,
                intended_behavior=form.intended_behavior.data,
                location=form.location.data,
                planned_time=form.planned_time.data,
                alternative_plan=form.alternative_plan.data,
                identity_id=form.identity_id.data or None,
                habit_id=form.habit_id.data or None,
            )
            flash("Implementation intention created.", "success")
            return redirect(url_for("psychology.intentions_view"))
        except PsychologyNotFoundError:
            abort(404)
        except PsychologyServiceError as exc:
            flash(str(exc), "warning")

    status_filter = request.args.get("status", "active")
    if status_filter not in (*INTENTION_STATUSES, "all"):
        status_filter = "active"
    intentions = list_intentions(current_user.id, status=status_filter)

    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "psychology/intentions.html",
            form=form,
            intentions=intentions,
            status_filter=status_filter,
        ),
        status_code,
    )


@psychology_bp.post("/intentions/<int:intention_id>/use")
@login_required
def use_intention_view(intention_id: int):
    """Log that an implementation intention cue triggered action today."""
    today = local_today(current_user.timezone)
    try:
        record_intention_used(current_user.id, intention_id, used_date=today)
    except PsychologyNotFoundError:
        abort(404)
    flash("Recorded usage of this implementation intention.", "success")
    return redirect(url_for("psychology.intentions_view"))


@psychology_bp.post("/intentions/<int:intention_id>/status")
@login_required
def intention_status_view(intention_id: int):
    """Update intention status (active, paused, archived)."""
    new_status = request.form.get("status", "active")
    try:
        change_intention_status(current_user.id, intention_id, status=new_status)
    except PsychologyNotFoundError:
        abort(404)
    except PsychologyServiceError as exc:
        flash(str(exc), "warning")
        return redirect(url_for("psychology.intentions_view"))

    flash(f"Implementation intention marked as {new_status}.", "info")
    return redirect(url_for("psychology.intentions_view"))


@psychology_bp.route("/challenges", methods=["GET", "POST"])
@login_required
def challenges_view():
    """Feature 4: Optional healthy Discomfort Challenges."""
    today = local_today(current_user.timezone)
    form = DiscomfortChallengeForm(planned_date=today)
    _populate_identity_and_habit_choices(form, current_user.id)

    if form.validate_on_submit():
        try:
            create_challenge(
                current_user.id,
                title=form.title.data,
                planned_date=form.planned_date.data,
                resistance_expected=form.resistance_expected.data,
                healthy_boundary=form.healthy_boundary.data,
                identity_id=form.identity_id.data or None,
            )
            flash("Challenge planned. Remember to honor your healthy boundary.", "success")
            return redirect(url_for("psychology.challenges_view"))
        except PsychologyNotFoundError:
            abort(404)
        except PsychologyServiceError as exc:
            flash(str(exc), "warning")

    status_filter = request.args.get("status", "all")
    if status_filter not in (*CHALLENGE_STATUSES, "all"):
        status_filter = "all"
    challenges = list_challenges(current_user.id, status=status_filter)
    resolve_form = ResolveChallengeForm(prefix="res")

    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "psychology/challenges.html",
            form=form,
            resolve_form=resolve_form,
            challenges=challenges,
            status_filter=status_filter,
            examples=DISCOMFORT_CHALLENGE_EXAMPLES,
        ),
        status_code,
    )


@psychology_bp.post("/challenges/<int:challenge_id>/resolve")
@login_required
def resolve_challenge_view(challenge_id: int):
    """Resolve a discomfort challenge as completed, modified, or skipped_wisely."""
    today = local_today(current_user.timezone)
    form = ResolveChallengeForm(prefix="res")
    if form.validate_on_submit():
        try:
            challenge = resolve_challenge(
                current_user.id,
                challenge_id,
                status=form.status.data,
                reflection_after=form.reflection_after.data,
                reference_date=today,
                add_to_efficacy=form.add_to_efficacy.data,
            )
        except PsychologyNotFoundError:
            abort(404)
        except PsychologyServiceError as exc:
            flash(str(exc), "warning")
            return redirect(url_for("psychology.challenges_view"))

        if challenge.status == "skipped_wisely":
            flash("Recorded as skipped wisely—protecting health and energy is sound self-regulation.", "info")
        else:
            flash("Challenge outcome recorded.", "success")
        return redirect(url_for("psychology.challenges_view"))

    flash("Invalid challenge outcome.", "warning")
    return redirect(url_for("psychology.challenges_view"))


@psychology_bp.route("/reflections", methods=["GET", "POST"])
@psychology_bp.route("/reflections/<date_str>", methods=["GET", "POST"])
@login_required
def reflection_view(date_str: str | None = None):
    """Feature 5: Daily Reflection with structured metacognitive prompts."""
    today = local_today(current_user.timezone)
    if date_str:
        try:
            target_date = date.fromisoformat(date_str)
        except ValueError:
            abort(404)
    else:
        target_date = today

    existing = get_reflection_for_date(current_user.id, target_date)
    if request.method == "GET":
        if existing is not None:
            form = DailyReflectionForm(
                reflection_date=existing.reflection_date,
                acted_on_priorities=existing.acted_on_priorities,
                priorities_note=existing.priorities_note or "",
                what_challenged_me=existing.what_challenged_me or "",
                what_i_learned=existing.what_i_learned or "",
                accomplished_despite_resistance=existing.accomplished_despite_resistance or "",
                tomorrow_improvement=existing.tomorrow_improvement or "",
                energy_level=str(existing.energy_level) if existing.energy_level else "",
                autonomy_feeling=str(existing.autonomy_feeling) if existing.autonomy_feeling else "",
            )
        else:
            form = DailyReflectionForm(reflection_date=target_date)
    else:
        form = DailyReflectionForm()

    if form.validate_on_submit():
        raw_energy = form.energy_level.data
        raw_auto = form.autonomy_feeling.data
        try:
            saved = upsert_daily_reflection(
                current_user.id,
                reflection_date=form.reflection_date.data,
                acted_on_priorities=form.acted_on_priorities.data,
                priorities_note=form.priorities_note.data,
                what_challenged_me=form.what_challenged_me.data,
                what_i_learned=form.what_i_learned.data,
                accomplished_despite_resistance=form.accomplished_despite_resistance.data,
                tomorrow_improvement=form.tomorrow_improvement.data,
                energy_level=int(raw_energy) if raw_energy else None,
                autonomy_feeling=int(raw_auto) if raw_auto else None,
                promote_resistance_win=form.promote_resistance_win.data,
            )
            flash(f"Daily reflection saved for {saved.reflection_date.strftime('%b %d, %Y')}.", "success")
            return redirect(
                url_for("psychology.reflection_view", date_str=saved.reflection_date.isoformat())
            )
        except PsychologyServiceError as exc:
            flash(str(exc), "warning")

    recent = list_recent_reflections(current_user.id, limit=14)
    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "psychology/reflections.html",
            form=form,
            target_date=target_date,
            existing=existing,
            recent_reflections=recent,
        ),
        status_code,
    )


@psychology_bp.route("/motivation", methods=["GET", "POST"])
@login_required
def motivation_view():
    """Feature 6: Self-Determination Theory support (autonomy, competence, meaningful goals)."""
    today = local_today(current_user.timezone)
    form = MeaningfulGoalForm()
    _populate_identity_and_habit_choices(form, current_user.id)

    if form.validate_on_submit():
        try:
            create_meaningful_goal(
                current_user.id,
                title=form.title.data,
                description=form.description.data,
                why_it_matters=form.why_it_matters.data,
                target_date=form.target_date.data,
                identity_id=form.identity_id.data or None,
            )
            flash("Meaningful goal added.", "success")
            return redirect(url_for("psychology.motivation_view"))
        except PsychologyNotFoundError:
            abort(404)
        except PsychologyServiceError as exc:
            flash(str(exc), "warning")

    overview = build_motivation_overview(current_user.id, reference_date=today)
    status_code = 400 if request.method == "POST" else 200
    return (
        render_template(
            "psychology/motivation.html",
            form=form,
            overview=overview,
        ),
        status_code,
    )


@psychology_bp.post("/motivation/goals/<int:goal_id>/complete")
@login_required
def complete_goal_view(goal_id: int):
    """Complete a meaningful goal and record it as Bandura competence evidence."""
    today = local_today(current_user.timezone)
    try:
        goal = complete_goal(current_user.id, goal_id, completion_date=today)
    except PsychologyNotFoundError:
        abort(404)
    flash(f"Goal completed: {goal.title}. Recorded in your mastery proof.", "success")
    return redirect(url_for("psychology.motivation_view"))
