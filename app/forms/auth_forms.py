"""Authentication and account preference forms."""

from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    EmailField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
)
from wtforms.fields.choices import SelectChoice
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, ValidationError

from app.services.timezone_service import is_valid_timezone

WEEKDAY_CHOICES = [
    SelectChoice("0", "Sunday"),
    SelectChoice("1", "Monday"),
    SelectChoice("2", "Tuesday"),
    SelectChoice("3", "Wednesday"),
    SelectChoice("4", "Thursday"),
    SelectChoice("5", "Friday"),
    SelectChoice("6", "Saturday"),
]


class RegisterForm(FlaskForm):
    """User registration form."""

    display_name = StringField(
        "Display Name",
        validators=[DataRequired(), Length(min=2, max=100)],
    )
    email = EmailField(
        "Email Address",
        validators=[DataRequired(), Email(), Length(max=255)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired(), Length(min=10, max=128)],
    )
    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(),
            EqualTo("password", message="Passwords must match."),
        ],
    )
    timezone = StringField(
        "Timezone",
        default="UTC",
        validators=[DataRequired(), Length(max=64)],
    )
    submit = SubmitField("Create FORGE Account")

    def validate_timezone(self, field: StringField) -> None:
        if not is_valid_timezone(field.data or ""):
            raise ValidationError("Invalid IANA timezone identifier (e.g., UTC or America/New_York).")


class LoginForm(FlaskForm):
    """User sign-in form."""

    email = EmailField(
        "Email Address",
        validators=[DataRequired(), Email(), Length(max=255)],
    )
    password = PasswordField(
        "Password",
        validators=[DataRequired()],
    )
    remember_me = BooleanField("Keep me signed in")
    submit = SubmitField("Sign In")


class SettingsForm(FlaskForm):
    """User profile and behavioral cadence preferences form."""

    display_name = StringField(
        "Display Name",
        validators=[DataRequired(), Length(min=2, max=100)],
    )
    timezone = StringField(
        "Timezone (IANA)",
        validators=[DataRequired(), Length(max=64)],
    )
    weekly_review_day = SelectField(
        "Preferred Weekly Review Day",
        choices=WEEKDAY_CHOICES,
        coerce=int,
        validators=[NumberRange(min=0, max=6)],
    )
    default_focus_minutes = IntegerField(
        "Default Focus Session (minutes)",
        validators=[DataRequired(), NumberRange(min=5, max=180)],
    )
    submit = SubmitField("Save Preferences")

    def validate_timezone(self, field: StringField) -> None:
        if not is_valid_timezone(field.data or ""):
            raise ValidationError("Invalid IANA timezone identifier (e.g., UTC or Europe/London).")


class ChangePasswordForm(FlaskForm):
    """Password rotation form for signed-in users."""

    current_password = PasswordField(
        "Current Password",
        validators=[DataRequired()],
    )
    new_password = PasswordField(
        "New Password",
        validators=[DataRequired(), Length(min=10, max=128)],
    )
    confirm_new_password = PasswordField(
        "Confirm New Password",
        validators=[
            DataRequired(),
            EqualTo("new_password", message="New passwords must match."),
        ],
    )
    submit = SubmitField("Update Password")
