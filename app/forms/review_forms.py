"""WTForms for AI-assisted Weekly Reviews and Reflective Personal Development Coach."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    SelectField,
    SelectMultipleField,
    SubmitField,
    TextAreaField,
    widgets,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional, ValidationError

from app.domain.constants import AI_DATA_SCOPE_CHOICES

DEFAULT_AUTHORIZED_SCOPES: list[str] = [
    "habits",
    "commitments",
    "tasks",
    "focus",
    "goals",
    "obstacles",
]


class MultiCheckboxField(SelectMultipleField):
    """Render multiple choices as accessible Bootstrap checkboxes without per-box HTML5 required."""

    widget = widgets.ListWidget(prefix_label=False)
    option_widget = widgets.CheckboxInput()


def _require_at_least_one_scope(message: str):
    """Validate >= 1 checked checkbox server-side without forcing all checkboxes required in HTML5."""

    def _validator(form, field):
        if not field.data:
            raise ValidationError(message)

    return _validator


class WeeklyReviewGenerateForm(FlaskForm):
    """Generate a grounded Weekly Review for a selected week and authorized data scopes."""

    week_start_date = DateField("Week Starting (Monday)", validators=[DataRequired()])
    authorized_scopes = MultiCheckboxField(
        "Data Scopes Authorized for Analysis",
        choices=AI_DATA_SCOPE_CHOICES,
        default=DEFAULT_AUTHORIZED_SCOPES,
        validators=[_require_at_least_one_scope("Select at least one behavioral data category.")],
    )
    consent_confirmed = BooleanField(
        "I authorize FORGE to analyze only the checked behavioral categories for this report (account identity/email is never shared).",
        validators=[DataRequired(message="Please confirm authorization before generating the review.")],
    )
    submit = SubmitField("Generate Weekly Review")


class WeeklyReviewNoteForm(FlaskForm):
    """Save the user's own reflection notes and mark a review complete."""

    user_reflection_note = TextAreaField(
        "Your Own Reflection & Next-Week Decision",
        validators=[Optional(), Length(max=3000)],
        render_kw={
            "rows": 3,
            "placeholder": "What resonates, what context was missing, and which small adjustment will you actually try?",
        },
    )
    submit = SubmitField("Mark Reviewed & Save Note")


class CoachQuestionForm(FlaskForm):
    """Ask the reflective Personal Development Coach a question grounded in authorized data."""

    question = TextAreaField(
        "Ask Your Reflective Coach",
        validators=[DataRequired(), Length(min=4, max=1000)],
        render_kw={
            "rows": 3,
            "placeholder": "e.g., Why am I struggling with consistency? Or: Am I scheduling too many activities?",
        },
    )
    lookback_days = SelectField(
        "Behavioral Window",
        choices=[
            SelectChoice("7", "Last 7 Days"),
            SelectChoice("14", "Last 14 Days"),
            SelectChoice("28", "Last 28 Days"),
            SelectChoice("60", "Last 60 Days"),
        ],
        default="28",
        coerce=int,
        validators=[DataRequired()],
    )
    authorized_scopes = MultiCheckboxField(
        "Data Scopes Coach May Inspect",
        choices=AI_DATA_SCOPE_CHOICES,
        default=DEFAULT_AUTHORIZED_SCOPES,
        validators=[_require_at_least_one_scope("Select at least one data scope to inspect.")],
    )
    consent_confirmed = BooleanField(
        "I authorize FORGE to inspect only the checked categories above to answer this question.",
        validators=[DataRequired(message="Please confirm authorization before submitting your question.")],
    )
    submit = SubmitField("Ask Reflective Coach")
