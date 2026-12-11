"""WTForms for Personal Commitments, Rescheduling, Exceptions, and Recovery Protocol."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.domain.constants import COMMITMENT_FREQUENCY_CHOICES, OBSTACLE_TAGS

REQUIRED_OBSTACLE_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in OBSTACLE_TAGS
]


class CommitmentForm(FlaskForm):
    """Create or edit a realistic personal commitment."""

    title = StringField(
        "Commitment Title",
        validators=[DataRequired(), Length(min=3, max=160)],
        render_kw={"placeholder": "e.g., Draft the 1-page project specification"},
    )
    description = TextAreaField(
        "Description (Optional)",
        validators=[Optional(), Length(max=1500)],
        render_kw={"rows": 2, "placeholder": "Context or boundaries for this promise"},
    )
    success_criteria = StringField(
        "Expected Result (Definition of Done)",
        validators=[DataRequired(), Length(min=3, max=255)],
        render_kw={"placeholder": "e.g., Saved and reviewed 1-page draft in workspace"},
    )
    minimum_effort = StringField(
        "Minimum Acceptable Effort (Fallback)",
        validators=[Optional(), Length(max=240)],
        render_kw={"placeholder": "e.g., Write at least the 3 section headings (10 minutes)"},
    )
    frequency = SelectField(
        "Frequency",
        choices=COMMITMENT_FREQUENCY_CHOICES,
        default="one_time",
        validators=[DataRequired()],
    )
    due_date = DateField("Deadline", validators=[DataRequired()])
    identity_id = SelectField(
        "Related Identity (Optional)",
        choices=[SelectChoice("0", "No identity linked")],
        coerce=int,
        default=0,
    )
    habit_id = SelectField(
        "Related Habit (Optional)",
        choices=[SelectChoice("0", "No habit linked")],
        coerce=int,
        default=0,
    )
    task_id = SelectField(
        "Related Task (Optional)",
        choices=[SelectChoice("0", "No task linked")],
        coerce=int,
        default=0,
    )
    goal_id = SelectField(
        "Related Goal (Optional)",
        choices=[SelectChoice("0", "No goal linked")],
        coerce=int,
        default=0,
    )
    submit = SubmitField("Save Commitment")


class FulfillCommitmentForm(FlaskForm):
    """Record fulfillment of a personal commitment."""

    outcome_note = TextAreaField(
        "Reflection / What Worked (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Note what helped you keep this commitment"},
    )
    add_to_evidence = BooleanField(
        "Record in linked Identity Evidence ledger",
        default=True,
    )
    submit = SubmitField("Mark Fulfilled")


class RescheduleCommitmentForm(FlaskForm):
    """Consciously reschedule or resize an active commitment."""

    new_due_date = DateField("New Deadline", validators=[DataRequired()])
    reason = StringField(
        "Reason for Rescheduling (Optional)",
        validators=[Optional(), Length(max=280)],
        render_kw={"placeholder": "e.g., Unexpected family obligation; adjusting realistically"},
    )
    adjusted_title = StringField(
        "Adjusted Title (Optional)",
        validators=[Optional(), Length(max=160)],
    )
    adjusted_success_criteria = StringField(
        "Adjusted Expected Result (Optional)",
        validators=[Optional(), Length(max=255)],
    )
    adjusted_minimum_effort = StringField(
        "Adjusted Minimum Effort (Optional)",
        validators=[Optional(), Length(max=240)],
    )
    submit = SubmitField("Reschedule Commitment")


class CancelCommitmentForm(FlaskForm):
    """Cancel an active commitment cleanly without guilt."""

    reason = StringField(
        "Why are you setting this aside? (Optional)",
        validators=[Optional(), Length(max=280)],
        render_kw={"placeholder": "e.g., Priorities shifted; no longer relevant"},
    )
    submit = SubmitField("Cancel Commitment")


class ExcuseCommitmentForm(FlaskForm):
    """Mark a commitment as affected by a legitimate exception."""

    obstacle_tag = SelectField(
        "Exception / Context",
        choices=REQUIRED_OBSTACLE_CHOICES,
        default="schedule_conflict",
        validators=[DataRequired()],
    )
    reason = StringField(
        "What legitimate exception occurred?",
        validators=[DataRequired(), Length(min=3, max=280)],
        render_kw={"placeholder": "e.g., Illness, travel disruption, or urgent family care"},
    )
    submit = SubmitField("Record Legitimate Exception")


class CommitmentRecoveryForm(FlaskForm):
    """5-Step Non-Punitive Recovery Protocol form after a missed commitment."""

    what_happened = TextAreaField(
        "1. What happened? (Stick to observable facts)",
        validators=[DataRequired(), Length(min=3, max=1000)],
        render_kw={"rows": 2, "placeholder": "Describe objectively what interfered—without self-criticism."},
    )
    obstacle_tag = SelectField(
        "2. Primary Obstacle",
        choices=REQUIRED_OBSTACLE_CHOICES,
        default="over_scoped",
        validators=[DataRequired()],
    )
    was_unrealistic = BooleanField(
        "3. Looking back, the original scope or deadline was unrealistic for my actual week."
    )
    is_legitimate_exception = BooleanField(
        "This was a legitimate exception (illness, emergency, unavoidable disruption) — do not count as a failure."
    )
    recovery_action = StringField(
        "5. Concrete Recovery Action (Next small step to rebuild momentum)",
        validators=[DataRequired(), Length(min=3, max=280)],
        render_kw={"placeholder": "e.g., Spend 10 quiet minutes drafting the outline today"},
    )
    create_adjusted_commitment = BooleanField(
        "4b. Create an adjusted, realistic replacement commitment"
    )
    adjusted_title = StringField(
        "Adjusted Commitment Title",
        validators=[Optional(), Length(max=160)],
    )
    adjusted_due_date = DateField(
        "Adjusted Deadline",
        validators=[Optional()],
    )
    adjusted_minimum_effort = StringField(
        "Adjusted Minimum Acceptable Effort",
        validators=[Optional(), Length(max=240)],
    )
    create_recovery_task = BooleanField(
        "Add the recovery action to Today's Tasks",
        default=True,
    )
    submit = SubmitField("Save Recovery Plan")
