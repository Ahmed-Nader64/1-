"""WTForms for Daily Tasks creation, editing, and rescheduling."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.domain.constants import TASK_PRIORITY_CHOICES


class DailyTaskForm(FlaskForm):
    """Full form for creating or editing a daily task."""

    title = StringField(
        "Task Title",
        validators=[DataRequired(), Length(min=2, max=160)],
        render_kw={"placeholder": "e.g., Outline chapter 2 notes"},
    )
    description = TextAreaField(
        "Details (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Concrete next step or definition of done"},
    )
    priority = SelectField(
        "Priority",
        choices=TASK_PRIORITY_CHOICES,
        default="medium",
        validators=[DataRequired()],
    )
    scheduled_date = DateField("Scheduled Date", validators=[DataRequired()])
    due_date = DateField("Deadline (Optional)", validators=[Optional()])
    identity_id = SelectField(
        "Connected Identity (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    goal_id = SelectField(
        "Connected Goal (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    submit = SubmitField("Save Task")


class QuickTaskForm(FlaskForm):
    """Compact task creation form embedded on the Today Dashboard."""

    title = StringField(
        "New Task",
        validators=[DataRequired(), Length(min=2, max=160)],
        render_kw={"placeholder": "Add an important task for today..."},
    )
    priority = SelectField(
        "Priority",
        choices=TASK_PRIORITY_CHOICES,
        default="medium",
        validators=[DataRequired()],
    )
    due_date = DateField("Deadline (Optional)", validators=[Optional()])
    identity_id = SelectField(
        "Identity",
        choices=[SelectChoice("0", "No identity")],
        coerce=int,
        default=0,
    )
    goal_id = SelectField(
        "Goal",
        choices=[SelectChoice("0", "No goal")],
        coerce=int,
        default=0,
    )
    submit = SubmitField("Add Task")


class RescheduleTaskForm(FlaskForm):
    """Reschedule an incomplete task to a new date."""

    scheduled_date = DateField("New Scheduled Date", validators=[DataRequired()])
    submit = SubmitField("Reschedule")
