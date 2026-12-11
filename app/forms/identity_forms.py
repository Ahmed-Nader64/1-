"""WTForms for Identity Management, habit linking, and behavioral evidence."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.domain.constants import (
    HABIT_SCHEDULE_CHOICES,
    IDENTITY_ACTIVE_EDIT_CHOICES,
    IDENTITY_CATEGORY_CHOICES,
    IDENTITY_COLOR_CHOICES,
)


class IdentityForm(FlaskForm):
    """Create or revise a desired personal identity."""

    name = StringField(
        "Identity Title",
        validators=[DataRequired(), Length(min=3, max=120)],
        render_kw={"placeholder": "e.g., I am a disciplined learner."},
    )
    category = SelectField(
        "Category",
        choices=IDENTITY_CATEGORY_CHOICES,
        default="personal_growth",
        validators=[DataRequired()],
    )
    status = SelectField(
        "Current Stage",
        choices=IDENTITY_ACTIVE_EDIT_CHOICES,
        default="active",
        validators=[DataRequired()],
    )
    color_hex = SelectField(
        "Accent Color",
        choices=IDENTITY_COLOR_CHOICES,
        default="#1E40AF",
        validators=[DataRequired()],
    )
    description = TextAreaField(
        "Description",
        validators=[Optional(), Length(max=1000)],
        render_kw={
            "rows": 2,
            "placeholder": "What does living this identity look like in practical daily terms?",
        },
    )
    why_it_matters = TextAreaField(
        "Personal Reason",
        validators=[Optional(), Length(max=1000)],
        render_kw={
            "rows": 2,
            "placeholder": "Why does becoming this kind of person matter to you?",
        },
    )
    who_it_serves = TextAreaField(
        "Who It Serves (Optional)",
        validators=[Optional(), Length(max=500)],
        render_kw={
            "rows": 2,
            "placeholder": "How does embodying this benefit others or your future self?",
        },
    )
    supporting_behaviors = TextAreaField(
        "Supporting Behaviors (One per line)",
        validators=[Optional(), Length(max=1500)],
        render_kw={
            "rows": 3,
            "placeholder": "Read 10 pages after evening tea\nKeep my book visible on the desk",
        },
    )
    submit = SubmitField("Save Identity")


class ConnectNewHabitForm(FlaskForm):
    """Create a new habit and link it directly to an identity."""

    title = StringField(
        "Habit Title",
        validators=[DataRequired(), Length(min=2, max=140)],
        render_kw={"placeholder": "e.g., Read 10 pages before sleep"},
    )
    minimum_version = StringField(
        "2-Minute Starter Version",
        validators=[DataRequired(), Length(min=2, max=200)],
        render_kw={"placeholder": "e.g., Read 1 page or 2 minutes"},
    )
    schedule_type = SelectField(
        "Cadence",
        choices=HABIT_SCHEDULE_CHOICES,
        default="daily",
        validators=[DataRequired()],
    )
    cue_trigger = StringField(
        "Cue / When (Optional)",
        validators=[Optional(), Length(max=200)],
        render_kw={"placeholder": "e.g., After making evening tea"},
    )
    cue_location = StringField(
        "Where (Optional)",
        validators=[Optional(), Length(max=140)],
        render_kw={"placeholder": "e.g., Reading chair"},
    )
    submit = SubmitField("Create & Connect Habit")


class LinkExistingHabitForm(FlaskForm):
    """Connect an existing user habit to this identity."""

    habit_id = SelectField(
        "Existing Habit",
        choices=[SelectChoice("", "Select a habit...")],
        coerce=int,
        validators=[DataRequired()],
    )
    submit = SubmitField("Connect Habit")


class IdentityEvidenceForm(FlaskForm):
    """Log concrete behavioral evidence supporting an identity."""

    summary = StringField(
        "Action / Evidence",
        validators=[DataRequired(), Length(min=3, max=280)],
        render_kw={"placeholder": "e.g., Completed 25 minutes of focused study despite low energy"},
    )
    evidence_date = DateField(
        "Date",
        validators=[DataRequired()],
    )
    habit_id = SelectField(
        "Connected Habit (Optional)",
        choices=[SelectChoice("0", "None / General action")],
        coerce=int,
        default=0,
    )
    note = TextAreaField(
        "Reflection Note (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "What helped you follow through?"},
    )
    submit = SubmitField("Record Evidence")
