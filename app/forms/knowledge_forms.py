"""WTForms for the lightweight Personal Knowledge Management repository."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import DateField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Length, Optional


class LearningRecordForm(FlaskForm):
    """Capture or edit a structured learning record connected to behavioral entities."""

    subject = StringField(
        "Subject",
        validators=[DataRequired(), Length(max=120)],
        render_kw={"placeholder": "e.g., Backend Engineering, Behavioral Psychology"},
    )
    topic = StringField(
        "Topic",
        validators=[DataRequired(), Length(max=200)],
        render_kw={"placeholder": "e.g., Flask Authentication & Session Security"},
    )
    learning_source = StringField(
        "Learning Source (Optional)",
        validators=[Optional(), Length(max=255)],
        render_kw={"placeholder": "Book, course, docs URL, paper, or mentor session"},
    )
    completion_date = DateField("Completion Date", validators=[DataRequired()])
    related_skills = StringField(
        "Related Skills (Comma-separated, Optional)",
        validators=[Optional(), Length(max=300)],
        render_kw={"placeholder": "e.g., Backend development, Python, SQLAlchemy"},
    )
    key_takeaways = TextAreaField(
        "Key Takeaways (One per line)",
        validators=[Optional(), Length(max=2500)],
        render_kw={
            "rows": 3,
            "placeholder": "Core concepts you understood clearly...",
        },
    )
    practical_applications = TextAreaField(
        "Practical Applications",
        validators=[Optional(), Length(max=2000)],
        render_kw={
            "rows": 3,
            "placeholder": "How will you apply this in an upcoming project or habit?",
        },
    )
    questions = TextAreaField(
        "Open Questions (One per line, Optional)",
        validators=[Optional(), Length(max=1500)],
        render_kw={
            "rows": 2,
            "placeholder": "What still needs clarification or further practice?",
        },
    )
    notes = TextAreaField(
        "Concise Notes (Optional)",
        validators=[Optional(), Length(max=4000)],
        render_kw={"rows": 3, "placeholder": "Supporting examples or details worth keeping"},
    )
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
    habit_id = SelectField(
        "Connected Habit (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    focus_session_id = SelectField(
        "Connected Focus Session (Optional)",
        choices=[SelectChoice("0", "None")],
        coerce=int,
        default=0,
    )
    submit = SubmitField("Save Learning Record")
