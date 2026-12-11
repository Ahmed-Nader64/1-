"""WTForms for the 4-step FORGE onboarding flow."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
    widgets,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import Length, Optional

from app.domain.constants import (
    COMMON_CHALLENGES,
    DEVELOPMENT_AREAS,
    IDENTITY_CATEGORY_CHOICES,
    IDENTITY_COLOR_CHOICES,
)


class MultiCheckboxField(SelectMultipleField):
    """Render multiple choices cleanly as checkboxes."""

    widget = widgets.ListWidget(prefix_label=False)
    option_widget = widgets.CheckboxInput()


class OnboardingIdentityForm(FlaskForm):
    """Concise identity creation form for Onboarding Step 1."""

    name = StringField(
        "Desired Identity Title",
        validators=[Optional(), Length(max=120)],
        render_kw={"placeholder": "e.g., I am a disciplined learner."},
    )
    category = SelectField(
        "Area / Category",
        choices=IDENTITY_CATEGORY_CHOICES,
        default="personal_growth",
    )
    color_hex = SelectField(
        "Accent Color",
        choices=IDENTITY_COLOR_CHOICES,
        default="#1E40AF",
    )
    why_it_matters = TextAreaField(
        "Personal Reason (Optional)",
        validators=[Optional(), Length(max=800)],
        render_kw={"rows": 2, "placeholder": "Why does this direction matter to you right now?"},
    )
    supporting_behaviors = TextAreaField(
        "Supporting Behaviors (Optional, one per line)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "e.g., Study 20 focused minutes before opening messages"},
    )
    submit = SubmitField("Add Identity")


class OnboardingAreasForm(FlaskForm):
    """Onboarding Step 2: select important areas of development."""

    areas = MultiCheckboxField(
        "Important Areas of Development",
        choices=[SelectChoice(slug, label) for slug, label, _ in DEVELOPMENT_AREAS],
    )
    custom_area = StringField(
        "Another focus area (Optional)",
        validators=[Optional(), Length(max=120)],
        render_kw={"placeholder": "e.g., Public speaking or financial calm"},
    )
    submit = SubmitField("Continue to Challenges")


class OnboardingChallengesForm(FlaskForm):
    """Onboarding Step 3: identify current behavioral obstacles."""

    challenges = MultiCheckboxField(
        "Current Challenges",
        choices=[SelectChoice(slug, label) for slug, label, _ in COMMON_CHALLENGES],
    )
    challenge_notes = TextAreaField(
        "Context or Pattern Notes (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 3, "placeholder": "When do these obstacles usually show up for you?"},
    )
    submit = SubmitField("Continue to Priorities")


class OnboardingPrioritiesForm(FlaskForm):
    """Onboarding Step 4: define initial concrete priorities."""

    priority_1 = StringField(
        "Priority 1",
        validators=[Optional(), Length(max=160)],
        render_kw={"placeholder": "e.g., Protect 25 minutes each morning for focused learning"},
    )
    priority_2 = StringField(
        "Priority 2 (Optional)",
        validators=[Optional(), Length(max=160)],
        render_kw={"placeholder": "e.g., Keep my phone outside the bedroom at night"},
    )
    priority_3 = StringField(
        "Priority 3 (Optional)",
        validators=[Optional(), Length(max=160)],
        render_kw={"placeholder": "e.g., Walk 15 minutes after lunch three times a week"},
    )
    submit = SubmitField("Complete Setup")
