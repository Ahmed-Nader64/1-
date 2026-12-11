"""Guided 4-step onboarding routes."""

from __future__ import annotations

from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app.domain.constants import (
    COMMON_CHALLENGES,
    DEVELOPMENT_AREAS,
    IDENTITY_EXAMPLES,
)
from app.forms.onboarding_forms import (
    OnboardingAreasForm,
    OnboardingChallengesForm,
    OnboardingIdentityForm,
    OnboardingPrioritiesForm,
)
from app.services.identity_service import (
    IdentityServiceError,
    create_identity,
    list_identities,
)
from app.services.onboarding_service import (
    get_or_create_profile,
    save_challenges,
    save_development_areas,
    save_priorities_and_complete,
    skip_onboarding,
)

onboarding_bp = Blueprint("onboarding", __name__, url_prefix="/onboarding")


@onboarding_bp.get("/")
@login_required
def index():
    """Entry point for onboarding, starting at Step 1."""
    return redirect(url_for("onboarding.step", step=1))


@onboarding_bp.route("/step/<int:step>", methods=["GET", "POST"])
@login_required
def step(step: int):
    """Render and process each step of the calm 4-step onboarding experience."""
    if step not in (1, 2, 3, 4):
        abort(404)

    profile = get_or_create_profile(current_user.id)
    identities = list_identities(current_user.id, view="active")

    if step == 1:
        form = OnboardingIdentityForm()
        if form.validate_on_submit():
            if not (form.name.data or "").strip():
                flash("Enter an identity title or pick an example below—or continue without adding one yet.", "info")
                return render_template(
                    "onboarding/step1_identities.html",
                    step=1,
                    form=form,
                    identities=identities,
                    examples=IDENTITY_EXAMPLES,
                )
            try:
                identity = create_identity(
                    current_user.id,
                    name=form.name.data,
                    why_it_matters=form.why_it_matters.data,
                    category=form.category.data,
                    supporting_behaviors=form.supporting_behaviors.data,
                    color_hex=form.color_hex.data,
                )
            except IdentityServiceError as exc:
                flash(str(exc), "warning")
                return (
                    render_template(
                        "onboarding/step1_identities.html",
                        step=1,
                        form=form,
                        identities=identities,
                        examples=IDENTITY_EXAMPLES,
                    ),
                    400,
                )

            flash(f"Added desired identity: {identity.name}", "success")
            return redirect(url_for("onboarding.step", step=1))

        return render_template(
            "onboarding/step1_identities.html",
            step=1,
            form=form,
            identities=identities,
            examples=IDENTITY_EXAMPLES,
        )

    if step == 2:
        form = OnboardingAreasForm(
            areas=profile.development_areas or [],
            custom_area=profile.custom_area or "",
        )
        if form.validate_on_submit():
            save_development_areas(
                current_user.id,
                areas=form.areas.data or [],
                custom_area=form.custom_area.data,
            )
            return redirect(url_for("onboarding.step", step=3))

        area_descriptions = {slug: summary for slug, _, summary in DEVELOPMENT_AREAS}
        return render_template(
            "onboarding/step2_areas.html",
            step=2,
            form=form,
            area_descriptions=area_descriptions,
        )

    if step == 3:
        form = OnboardingChallengesForm(
            challenges=profile.current_challenges or [],
            challenge_notes=profile.challenge_notes or "",
        )
        if form.validate_on_submit():
            save_challenges(
                current_user.id,
                challenges=form.challenges.data or [],
                challenge_notes=form.challenge_notes.data,
            )
            return redirect(url_for("onboarding.step", step=4))

        challenge_descriptions = {slug: summary for slug, _, summary in COMMON_CHALLENGES}
        return render_template(
            "onboarding/step3_challenges.html",
            step=3,
            form=form,
            challenge_descriptions=challenge_descriptions,
        )

    existing = profile.initial_priorities or []
    form = OnboardingPrioritiesForm(
        priority_1=existing[0] if len(existing) > 0 else "",
        priority_2=existing[1] if len(existing) > 1 else "",
        priority_3=existing[2] if len(existing) > 2 else "",
    )
    if form.validate_on_submit():
        save_priorities_and_complete(
            current_user,
            priorities=[
                form.priority_1.data or "",
                form.priority_2.data or "",
                form.priority_3.data or "",
            ],
        )
        flash("Your FORGE workspace is ready. You can evolve your identities and priorities anytime.", "success")
        return redirect(url_for("main.index"))

    return render_template(
        "onboarding/step4_priorities.html",
        step=4,
        form=form,
        identities=identities,
        profile=profile,
    )


@onboarding_bp.post("/skip")
@login_required
def skip():
    """Allow users to skip onboarding and return later if desired."""
    skip_onboarding(current_user)
    flash("Setup skipped for now. You can revisit your identities and priorities anytime.", "info")
    return redirect(url_for("main.index"))
