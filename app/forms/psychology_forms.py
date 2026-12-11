"""WTForms for the 6 modules of the Psychological Development Engine."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.domain.constants import (
    CHALLENGE_RESOLVE_CHOICES,
    EXPERIENCED_DIFFICULTY_CHOICES,
    PRIORITY_ALIGNMENT_CHOICES,
    SELF_EFFICACY_TYPE_CHOICES,
)

SCALE_1_TO_5_CHOICES: list[SelectChoice] = [
    SelectChoice("", "Skip rating"),
    SelectChoice("1", "1 — Very low"),
    SelectChoice("2", "2 — Low"),
    SelectChoice("3", "3 — Moderate"),
    SelectChoice("4", "4 — High"),
    SelectChoice("5", "5 — Very high"),
]


class SelfEfficacyForm(FlaskForm):
    """Record an achievement, difficult task completed, or recognized skill growth."""

    title = StringField(
        "What did you accomplish or improve?",
        validators=[DataRequired(), Length(min=3, max=160)],
        render_kw={"placeholder": "e.g., Finished debugging the tricky query without avoiding it"},
    )
    record_type = SelectField(
        "Type",
        choices=SELF_EFFICACY_TYPE_CHOICES,
        default="achievement",
        validators=[DataRequired()],
    )
    record_date = DateField("Date", validators=[DataRequired()])
    difficulty_faced = SelectField(
        "Difficulty Faced (1–5)",
        choices=EXPERIENCED_DIFFICULTY_CHOICES,
        default="",
    )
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
    what_helped = TextAreaField(
        "What helped you succeed? (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Which strategy, environment tweak, or mindset helped?"},
    )
    ability_growth_note = TextAreaField(
        "What capability growth do you notice? (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "How is this different from what you could do a month ago?"},
    )
    also_add_identity_evidence = BooleanField(
        "Also add to linked Identity Evidence",
        default=True,
    )
    submit = SubmitField("Record Mastery Proof")


class ImplementationIntentionForm(FlaskForm):
    """Define 'When situation X occurs, I will perform behavior Y'."""

    trigger_situation = StringField(
        "When situation X occurs (Trigger)",
        validators=[DataRequired(), Length(min=3, max=220)],
        render_kw={"placeholder": "e.g., When I finish lunch and sit back at my desk"},
    )
    intended_behavior = StringField(
        "I will perform behavior Y (Concrete Action)",
        validators=[DataRequired(), Length(min=3, max=220)],
        render_kw={"placeholder": "e.g., I will open my study notes and work for 20 minutes"},
    )
    location = StringField(
        "Location (Where)",
        validators=[Optional(), Length(max=140)],
        render_kw={"placeholder": "e.g., Quiet desk corner"},
    )
    planned_time = TimeField("Planned Time (Optional)", validators=[Optional()])
    alternative_plan = StringField(
        "Alternative Plan (If disrupted)",
        validators=[Optional(), Length(max=240)],
        render_kw={"placeholder": "e.g., If meetings run over, do 5 minutes right after work"},
    )
    identity_id = SelectField(
        "Supports Identity (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    habit_id = SelectField(
        "Linked Habit (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    submit = SubmitField("Save Implementation Intention")


class DiscomfortChallengeForm(FlaskForm):
    """Create an optional healthy discomfort challenge."""

    title = StringField(
        "Challenge Action",
        validators=[DataRequired(), Length(min=3, max=160)],
        render_kw={"placeholder": "e.g., Start studying despite low motivation"},
    )
    planned_date = DateField("Planned Date", validators=[DataRequired()])
    identity_id = SelectField(
        "Aligned Identity (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    resistance_expected = StringField(
        "Expected Resistance (Optional)",
        validators=[Optional(), Length(max=220)],
        render_kw={"placeholder": "e.g., Temptation to delay for 20 minutes of scrolling"},
    )
    healthy_boundary = StringField(
        "Healthy Boundary (Guardrail against overexertion)",
        validators=[Optional(), Length(max=240)],
        render_kw={"placeholder": "e.g., Stop if unwell or overly fatigued; 15-min minimum is enough"},
    )
    submit = SubmitField("Create Challenge")


class ResolveChallengeForm(FlaskForm):
    """Reflect on and resolve a discomfort challenge."""

    status = SelectField(
        "Outcome",
        choices=CHALLENGE_RESOLVE_CHOICES,
        default="completed",
        validators=[DataRequired()],
    )
    reflection_after = TextAreaField(
        "What did you notice afterward? (Optional)",
        validators=[Optional(), Length(max=800)],
        render_kw={"rows": 2, "placeholder": "Once started, was the resistance smaller than expected?"},
    )
    add_to_efficacy = BooleanField("Record completed challenge in Self-Efficacy log", default=True)
    submit = SubmitField("Save Outcome")


class DailyReflectionForm(FlaskForm):
    """Structured metacognitive & self-regulation daily reflection prompts."""

    reflection_date = DateField("Reflection Date", validators=[DataRequired()])
    acted_on_priorities = SelectField(
        "Did I act according to my priorities today?",
        choices=PRIORITY_ALIGNMENT_CHOICES,
        default="mostly",
        validators=[DataRequired()],
    )
    priorities_note = TextAreaField(
        "Priority Reflection (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Where did your actions match or drift from what mattered most?"},
    )
    what_challenged_me = TextAreaField(
        "What challenged me today?",
        validators=[Optional(), Length(max=1200)],
        render_kw={"rows": 2, "placeholder": "External interruptions, low energy, unclear scope, or internal resistance"},
    )
    what_i_learned = TextAreaField(
        "What did I learn about myself?",
        validators=[Optional(), Length(max=1200)],
        render_kw={"rows": 2, "placeholder": "Patterns in your energy, cues, environment, or thinking"},
    )
    accomplished_despite_resistance = TextAreaField(
        "What did I accomplish despite resistance?",
        validators=[Optional(), Length(max=1200)],
        render_kw={"rows": 2, "placeholder": "Even a 2-minute step or starting when reluctant counts"},
    )
    tomorrow_improvement = TextAreaField(
        "What can I improve tomorrow?",
        validators=[Optional(), Length(max=1200)],
        render_kw={"rows": 2, "placeholder": "One concrete environmental or scheduling adjustment"},
    )
    energy_level = SelectField(
        "Energy Level Today (Optional)",
        choices=SCALE_1_TO_5_CHOICES,
        default="",
    )
    autonomy_feeling = SelectField(
        "Sense of Personal Choice / Autonomy Today (Optional)",
        choices=SCALE_1_TO_5_CHOICES,
        default="",
    )
    promote_resistance_win = BooleanField(
        "Promote 'Accomplished despite resistance' to Self-Efficacy log"
    )
    submit = SubmitField("Save Daily Reflection")


class MeaningfulGoalForm(FlaskForm):
    """Create a personally meaningful goal grounded in Self-Determination Theory."""

    title = StringField(
        "Meaningful Goal",
        validators=[DataRequired(), Length(min=3, max=140)],
        render_kw={"placeholder": "e.g., Build and ship a clean portfolio project"},
    )
    identity_id = SelectField(
        "Aligned Identity (Optional)",
        choices=[SelectChoice("0", "No identity linked")],
        coerce=int,
        default=0,
    )
    target_date = DateField("Target Date (Optional)", validators=[Optional()])
    why_it_matters = TextAreaField(
        "Why does this personally matter to you?",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Connect to your own values, curiosity, or growth—not external pressure"},
    )
    description = TextAreaField(
        "Scope & Approach (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2},
    )
    submit = SubmitField("Save Meaningful Goal")
