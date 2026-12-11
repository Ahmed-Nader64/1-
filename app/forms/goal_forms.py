"""WTForms for Long-Term Goals, Milestones, and Evidence-Based Skill Assessments."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional

from app.domain.constants import (
    GOAL_HORIZON_CHOICES,
    GOAL_PRIORITY_CHOICES,
    GOAL_STATUS_CHOICES,
    IDENTITY_CATEGORY_CHOICES,
    SKILL_ASSESSMENT_CHOICES,
)


class GoalForm(FlaskForm):
    """Create or edit a short-, medium-, or long-term goal."""

    title = StringField(
        "Goal Title",
        validators=[DataRequired(), Length(min=3, max=140)],
        render_kw={"placeholder": "e.g., Become proficient in web development"},
    )
    horizon = SelectField(
        "Time Horizon",
        choices=GOAL_HORIZON_CHOICES,
        default="medium_term",
        validators=[DataRequired()],
    )
    category = SelectField(
        "Category",
        choices=IDENTITY_CATEGORY_CHOICES,
        default="personal_growth",
        validators=[DataRequired()],
    )
    priority = SelectField(
        "Priority",
        choices=GOAL_PRIORITY_CHOICES,
        default="medium",
        validators=[DataRequired()],
    )
    status = SelectField(
        "Status",
        choices=GOAL_STATUS_CHOICES,
        default="active",
        validators=[DataRequired()],
    )
    identity_id = SelectField(
        "Related Identity (Optional)",
        choices=[SelectChoice("0", "No identity linked")],
        coerce=int,
        default=0,
    )
    start_date = DateField("Start Date (Optional)", validators=[Optional()])
    target_date = DateField("Target Date (Optional)", validators=[Optional()])
    description = TextAreaField(
        "Description",
        validators=[Optional(), Length(max=2500)],
        render_kw={
            "rows": 3,
            "placeholder": "What does achieving this goal concretely look like?",
        },
    )
    why_it_matters = TextAreaField(
        "Motivation (Why It Matters)",
        validators=[Optional(), Length(max=2000)],
        render_kw={
            "rows": 3,
            "placeholder": "Why does this goal matter personally to your growth and values?",
        },
    )
    measurable_outcomes = TextAreaField(
        "Measurable Outcomes (One per line, Optional)",
        validators=[Optional(), Length(max=2000)],
        render_kw={
            "rows": 3,
            "placeholder": "Deploy 1 full-stack Flask web app with authentication & tests\nWrite clean SQL migrations",
        },
    )
    initial_milestones = TextAreaField(
        "Initial Milestones (One per line, Optional)",
        validators=[Optional(), Length(max=2500)],
        render_kw={
            "rows": 4,
            "placeholder": "Complete HTML and CSS\nLearn JavaScript\nLearn Flask\nBuild a complete application\nDeploy a project",
        },
    )
    habit_ids = SelectMultipleField(
        "Connected Habits (Optional)",
        choices=[],
        coerce=int,
        validators=[Optional()],
        render_kw={"size": 4},
    )
    skill_ids = SelectMultipleField(
        "Connected Skills (Optional)",
        choices=[],
        coerce=int,
        validators=[Optional()],
        render_kw={"size": 4},
    )
    submit = SubmitField("Save Goal")


class GoalMilestoneForm(FlaskForm):
    """Add an ordered milestone toward a goal."""

    title = StringField(
        "Milestone Title",
        validators=[DataRequired(), Length(min=2, max=160)],
        render_kw={"placeholder": "e.g., Complete HTML and CSS"},
    )
    target_date = DateField("Target Date (Optional)", validators=[Optional()])
    description = TextAreaField(
        "Milestone Scope (Optional)",
        validators=[Optional(), Length(max=1000)],
        render_kw={"rows": 2, "placeholder": "Definition of done for this milestone"},
    )
    submit = SubmitField("Add Milestone")


class SkillForm(FlaskForm):
    """Register a skill to develop and evaluate manually via concrete evidence."""

    name = StringField(
        "Skill Name",
        validators=[DataRequired(), Length(min=2, max=100)],
        render_kw={"placeholder": "e.g., Backend Development, Public Speaking"},
    )
    category = SelectField(
        "Category",
        choices=IDENTITY_CATEGORY_CHOICES,
        default="learning",
        validators=[DataRequired()],
    )
    identity_id = SelectField(
        "Related Identity (Optional)",
        choices=[SelectChoice("0", "No identity linked")],
        coerce=int,
        default=0,
    )
    goal_id = SelectField(
        "Connect to Goal (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    description = TextAreaField(
        "Scope & Criteria (Optional)",
        validators=[Optional(), Length(max=1500)],
        render_kw={
            "rows": 2,
            "placeholder": "What real-world capability defines growth in this skill?",
        },
    )
    submit = SubmitField("Create Skill")


class SkillAssessmentForm(FlaskForm):
    """Manually assess skill proficiency strictly from verifiable behavioral evidence."""

    assessed_level = SelectField(
        "Assessed Proficiency Level",
        choices=SKILL_ASSESSMENT_CHOICES,
        validators=[DataRequired()],
    )
    assessed_date = DateField("Assessment Date", validators=[DataRequired()])
    goal_id = SelectField(
        "Related Goal (Optional)",
        choices=[SelectChoice("0", "No goal linked")],
        coerce=int,
        default=0,
    )
    learning_record_id = SelectField(
        "Supporting Learning Record (Optional)",
        choices=[SelectChoice("0", "No learning record linked")],
        coerce=int,
        default=0,
    )
    evidence_summary = TextAreaField(
        "Concrete Evidence (Required)",
        validators=[DataRequired(), Length(min=10, max=2500)],
        render_kw={
            "rows": 3,
            "placeholder": "What tangible project, artifact, bug fix, or demonstration supports this level?",
        },
    )
    strengths_note = TextAreaField(
        "What Worked / Demonstrated Strengths (Optional)",
        validators=[Optional(), Length(max=1500)],
        render_kw={"rows": 2},
    )
    next_gap_note = TextAreaField(
        "Next Deliberate Gap to Close (Optional)",
        validators=[Optional(), Length(max=1500)],
        render_kw={"rows": 2},
    )
    submit = SubmitField("Record Evidence Assessment")
