"""WTForms for Focus Sessions (live timer controls and manual session logging)."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import DateField, IntegerField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.domain.constants import FOCUS_SESSION_TYPE_CHOICES, OBSTACLE_TAG_CHOICES

FOCUS_STATUS_CHOICES: list[SelectChoice] = [
    SelectChoice("completed", "Completed"),
    SelectChoice("interrupted", "Interrupted"),
    SelectChoice("aborted", "Stopped Early"),
]


class FocusSessionForm(FlaskForm):
    """Log an intentional focus session manually or from historical work."""

    session_date = DateField("Date", validators=[DataRequired()])
    session_type = SelectField(
        "Session Type",
        choices=FOCUS_SESSION_TYPE_CHOICES,
        default="pomodoro",
        validators=[Optional()],
    )
    planned_minutes = IntegerField(
        "Planned Minutes",
        validators=[DataRequired(), NumberRange(min=1, max=240)],
        default=25,
    )
    actual_minutes = IntegerField(
        "Actual Focused Minutes",
        validators=[DataRequired(), NumberRange(min=0, max=480)],
        default=25,
    )
    status = SelectField(
        "Outcome",
        choices=FOCUS_STATUS_CHOICES,
        default="completed",
        validators=[DataRequired()],
    )
    interruption_count = IntegerField(
        "Interruptions",
        validators=[Optional(), NumberRange(min=0, max=100)],
        default=0,
    )
    intention_note = StringField(
        "Session Intention",
        validators=[Optional(), Length(max=255)],
        render_kw={"placeholder": "What single concrete output did you focus on?"},
    )
    identity_id = SelectField(
        "Identity (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    habit_id = SelectField(
        "Habit (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    goal_id = SelectField(
        "Goal (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    task_id = SelectField(
        "Daily Task (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    obstacle_tag = SelectField(
        "Distraction / Obstacle (If interrupted)",
        choices=OBSTACLE_TAG_CHOICES,
        default="",
    )
    outcome_note = TextAreaField(
        "Session Notes (Optional)",
        validators=[Optional(), Length(max=800)],
        render_kw={"rows": 2},
    )
    submit = SubmitField("Log Focus Session")
