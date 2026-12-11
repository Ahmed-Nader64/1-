"""WTForms for Atomic Habits creation, rescheduling, target updates, stacking, and practice logs."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    FloatField,
    IntegerField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
    widgets,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.domain.constants import (
    EXPERIENCED_DIFFICULTY_CHOICES,
    HABIT_DIFFICULTY_CHOICES,
    HABIT_LOG_STATUS_CHOICES,
    HABIT_SCHEDULE_CHOICES,
    HABIT_STATUS_CHOICES,
    HABIT_TYPE_CHOICES,
    IDENTITY_CATEGORY_CHOICES,
    OBSTACLE_TAG_CHOICES,
    WEEKDAY_BIT_CHOICES,
)


class WeekdayCheckboxField(SelectMultipleField):
    """Render weekday options as compact inline checkboxes."""

    widget = widgets.ListWidget(prefix_label=False)
    option_widget = widgets.CheckboxInput()


class HabitForm(FlaskForm):
    """Full Atomic Habits creation & design form."""

    title = StringField(
        "Habit Name",
        validators=[DataRequired(), Length(min=2, max=140)],
        render_kw={"placeholder": "e.g., Read 10 pages or Avoid late-night scrolling"},
    )
    description = TextAreaField(
        "Description (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "What does practicing this habit look like?"},
    )
    category = SelectField(
        "Category",
        choices=IDENTITY_CATEGORY_CHOICES,
        default="personal_growth",
        validators=[DataRequired()],
    )
    identity_id = SelectField(
        "Related Identity",
        choices=[SelectChoice("0", "No identity linked yet")],
        coerce=int,
        default=0,
    )
    habit_type = SelectField(
        "Habit Type",
        choices=HABIT_TYPE_CHOICES,
        default="completion",
        validators=[DataRequired()],
    )
    start_date = DateField(
        "Start Date",
        validators=[DataRequired()],
    )
    status = SelectField(
        "Status",
        choices=HABIT_STATUS_CHOICES,
        default="active",
        validators=[DataRequired()],
    )

    # Target & Easy Law
    target_value = FloatField(
        "Target Value",
        validators=[Optional(), NumberRange(min=0.01, max=100000)],
        render_kw={"placeholder": "e.g., 25 or 10"},
    )
    target_unit = StringField(
        "Target Unit",
        validators=[Optional(), Length(max=32)],
        render_kw={"placeholder": "e.g., minutes, pages, reps, times"},
    )
    minimum_version = StringField(
        "Minimum Viable Version (2-Minute Rule)",
        validators=[DataRequired(), Length(min=2, max=200)],
        render_kw={"placeholder": "e.g., Open book and read 1 page"},
    )
    difficulty = SelectField(
        "Perceived Difficulty",
        choices=HABIT_DIFFICULTY_CHOICES,
        default="moderate",
        validators=[DataRequired()],
    )

    # Schedule & Frequency (used during initial creation; updated via Reschedule later)
    schedule_type = SelectField(
        "Frequency / Schedule",
        choices=HABIT_SCHEDULE_CHOICES,
        default="daily",
        validators=[DataRequired()],
    )
    weekdays = WeekdayCheckboxField(
        "Specific Weekdays",
        choices=WEEKDAY_BIT_CHOICES,
        coerce=int,
    )
    times_per_week = IntegerField(
        "Times per Week (1–7)",
        validators=[Optional(), NumberRange(min=1, max=7)],
        default=3,
    )
    interval_days = IntegerField(
        "Repeat Every N Days",
        validators=[Optional(), NumberRange(min=1, max=365)],
        default=2,
    )
    preferred_time = TimeField(
        "Preferred Time (Optional)",
        validators=[Optional()],
    )
    reminder_enabled = BooleanField("Enable reminder cue")
    reminder_time = TimeField(
        "Reminder Time (Optional)",
        validators=[Optional()],
    )

    # Atomic Habits Four Laws
    cue_trigger = StringField(
        "Cue / Implementation Intention (When / After...)",
        validators=[Optional(), Length(max=200)],
        render_kw={"placeholder": "e.g., After I pour my morning coffee"},
    )
    cue_location = StringField(
        "Location (Where)",
        validators=[Optional(), Length(max=140)],
        render_kw={"placeholder": "e.g., At my study desk"},
    )
    routine_steps = TextAreaField(
        "Routine Steps",
        validators=[Optional(), Length(max=1500)],
        render_kw={"rows": 2, "placeholder": "Concrete sequence of actions you take once cued"},
    )
    motivation_note = TextAreaField(
        "Personal Motivation (Make it Attractive)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Why is this energizing or paired with something you enjoy?"},
    )
    environment_setup = TextAreaField(
        "Environment Setup (Make it Easy)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "How will you reduce startup friction ahead of time?"},
    )
    reward_note = TextAreaField(
        "Immediate Reward (Make it Satisfying)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Healthy immediate closure or reward after completing"},
    )

    # Bad Habit Redesign (Inversion of the 4 Laws for Abstinence Habits)
    bad_habit_trigger = TextAreaField(
        "Trigger Identification (Make it Invisible)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "What time, emotion, place, or cue triggers the unwanted habit?"},
    )
    environment_change = TextAreaField(
        "Environment Changes",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "What cues will you remove from sight?"},
    )
    friction_plan = TextAreaField(
        "Friction Creation (Make it Difficult)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "How will you add steps or delay before the unwanted behavior?"},
    )
    alternative_behavior = TextAreaField(
        "Alternative Replacement Behavior",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "When the trigger hits, what healthy behavior will you do instead?"},
    )

    # Optional Initial Stack on Creation
    stack_after_habit_id = SelectField(
        "Stack After Existing Habit (Optional)",
        choices=[SelectChoice("0", "Do not stack right now")],
        coerce=int,
        default=0,
    )
    transition_cue = StringField(
        "Stack Transition Note (Optional)",
        validators=[Optional(), Length(max=200)],
        render_kw={"placeholder": "e.g., Immediately after finishing the anchor habit"},
    )

    submit = SubmitField("Save Habit")


class RescheduleHabitForm(FlaskForm):
    """Non-destructive rescheduling form preserving past habit history."""

    schedule_type = SelectField(
        "Frequency / Schedule",
        choices=HABIT_SCHEDULE_CHOICES,
        validators=[DataRequired()],
    )
    weekdays = WeekdayCheckboxField(
        "Specific Weekdays",
        choices=WEEKDAY_BIT_CHOICES,
        coerce=int,
    )
    times_per_week = IntegerField(
        "Times per Week (1–7)",
        validators=[Optional(), NumberRange(min=1, max=7)],
    )
    interval_days = IntegerField(
        "Repeat Every N Days",
        validators=[Optional(), NumberRange(min=1, max=365)],
    )
    preferred_time = TimeField("Preferred Time (Optional)", validators=[Optional()])
    reminder_enabled = BooleanField("Enable reminder cue")
    reminder_time = TimeField("Reminder Time (Optional)", validators=[Optional()])
    effective_from = DateField("Effective From", validators=[DataRequired()])
    change_note = StringField(
        "Reason for Rescheduling (Optional)",
        validators=[Optional(), Length(max=200)],
        render_kw={"placeholder": "e.g., Moving study block after Tuesday meetings"},
    )
    submit = SubmitField("Save New Schedule")


class ChangeTargetForm(FlaskForm):
    """Non-destructive target, minimum version, and difficulty adjustment form."""

    target_value = FloatField(
        "Target Value",
        validators=[Optional(), NumberRange(min=0.01, max=100000)],
    )
    target_unit = StringField(
        "Target Unit",
        validators=[Optional(), Length(max=32)],
    )
    minimum_version = StringField(
        "2-Minute Minimum Version",
        validators=[DataRequired(), Length(min=2, max=200)],
    )
    difficulty = SelectField(
        "Difficulty",
        choices=HABIT_DIFFICULTY_CHOICES,
        validators=[DataRequired()],
    )
    change_reason = StringField(
        "Adjustment Note (Optional)",
        validators=[Optional(), Length(max=280)],
        render_kw={"placeholder": "e.g., Scaling up after two steady weeks"},
    )
    submit = SubmitField("Update Target")


class HabitStackForm(FlaskForm):
    """Connect an anchor habit to a stacked follow-on habit."""

    anchor_habit_id = SelectField(
        "After This Habit (Anchor)",
        choices=[],
        coerce=int,
        validators=[DataRequired()],
    )
    stacked_habit_id = SelectField(
        "I Will Do This Habit Next",
        choices=[],
        coerce=int,
        validators=[DataRequired()],
    )
    transition_cue = StringField(
        "Transition Cue (Optional)",
        validators=[Optional(), Length(max=200)],
        render_kw={"placeholder": "e.g., Right after closing my notebook"},
    )
    submit = SubmitField("Connect Habits")


class HabitPracticeLogForm(FlaskForm):
    """Immediate feedback & completion-history entry on a habit detail page."""

    log_date = DateField("Date", validators=[DataRequired()])
    status = SelectField(
        "Outcome",
        choices=HABIT_LOG_STATUS_CHOICES,
        default="completed",
        validators=[DataRequired()],
    )
    achieved_value = FloatField(
        "Amount / Duration Achieved (Optional)",
        validators=[Optional(), NumberRange(min=0, max=100000)],
        render_kw={"placeholder": "e.g., 12"},
    )
    experienced_difficulty = SelectField(
        "Difficulty Experienced (Optional)",
        choices=EXPERIENCED_DIFFICULTY_CHOICES,
        default="",
    )
    obstacle_tag = SelectField(
        "Obstacle / Friction (If missed or difficult)",
        choices=OBSTACLE_TAG_CHOICES,
        default="",
    )
    note = TextAreaField(
        "Reflection Note (Optional)",
        validators=[Optional(), Length(max=800)],
        render_kw={"rows": 2, "placeholder": "What worked or got in the way?"},
    )
    add_to_evidence = BooleanField("Also add to linked Identity Evidence ledger", default=True)
    submit = SubmitField("Record Practice")
