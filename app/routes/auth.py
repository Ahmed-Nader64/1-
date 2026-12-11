"""Authentication and user preference routes."""

from __future__ import annotations

from urllib.parse import urlsplit

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, session, url_for
from flask_login import current_user, login_required, login_user, logout_user

from app.forms.auth_forms import ChangePasswordForm, LoginForm, RegisterForm, SettingsForm
from app.services.auth_service import (
    AuthServiceError,
    authenticate_user,
    change_user_password,
    register_user,
    update_user_preferences,
)
from app.services.rate_limit import is_rate_limited, record_attempt, reset_attempts

auth_bp = Blueprint("auth", __name__)


def _is_safe_redirect_url(target: str | None) -> bool:
    """Ensure next redirect stays within the same origin."""
    if not target or target.startswith("//") or "\\" in target:
        return False
    parsed = urlsplit(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/")


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    """Register a new FORGE user."""
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = RegisterForm()
    if form.validate_on_submit():
        try:
            user = register_user(
                email=form.email.data,
                display_name=form.display_name.data,
                password=form.password.data,
                timezone_name=form.timezone.data,
            )
        except AuthServiceError as exc:
            flash(str(exc), "warning")
            return render_template("auth/register.html", form=form), 400

        session.clear()
        g.pop("csrf_token", None)
        login_user(user)
        current_app.logger.info("New user registered: user_id=%s", user.id)
        flash("Welcome to FORGE. Let's outline your direction.", "success")
        return redirect(url_for("onboarding.step", step=1))

    return render_template("auth/register.html", form=form)


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate an existing user."""
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))

    form = LoginForm()
    if form.validate_on_submit():
        rate_limited = bool(current_app.config.get("AUTH_RATE_LIMIT_ENABLED", True))
        max_attempts = int(current_app.config.get("AUTH_RATE_LIMIT_MAX_ATTEMPTS", 10))
        window_seconds = int(current_app.config.get("AUTH_RATE_LIMIT_WINDOW_SECONDS", 300))
        norm_email = (form.email.data or "").strip().lower()
        rate_key = f"login:{request.remote_addr or 'unknown'}:{norm_email}"

        if rate_limited and is_rate_limited(
            rate_key, max_attempts=max_attempts, window_seconds=window_seconds
        ):
            current_app.logger.warning("Rate limit exceeded on /login for %s", rate_key)
            abort(429)

        user = authenticate_user(
            email=form.email.data,
            password=form.password.data,
        )
        if user is None:
            if rate_limited:
                record_attempt(rate_key, window_seconds=window_seconds)
            flash("Invalid email or password.", "danger")
            return render_template("auth/login.html", form=form), 401

        if rate_limited:
            reset_attempts(rate_key)
        session.clear()
        g.pop("csrf_token", None)
        login_user(user, remember=form.remember_me.data)
        current_app.logger.info("User signed in: user_id=%s", user.id)

        next_page = request.args.get("next")
        if _is_safe_redirect_url(next_page):
            return redirect(next_page)
        return redirect(url_for("main.index"))

    return render_template("auth/login.html", form=form)


@auth_bp.post("/logout")
@login_required
def logout():
    """Sign out the current user."""
    user_id = current_user.id
    logout_user()
    session.clear()
    g.pop("csrf_token", None)
    current_app.logger.info("User signed out: user_id=%s", user_id)
    flash("You have been signed out.", "info")
    return redirect(url_for("main.index"))


@auth_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    """View and update user behavioral system preferences."""
    form = SettingsForm(obj=current_user)
    password_form = ChangePasswordForm(prefix="pwd")
    if form.validate_on_submit():
        try:
            update_user_preferences(
                current_user,
                display_name=form.display_name.data,
                timezone_name=form.timezone.data,
                weekly_review_day=form.weekly_review_day.data,
                default_focus_minutes=form.default_focus_minutes.data,
            )
        except AuthServiceError as exc:
            flash(str(exc), "warning")
            return render_template("auth/settings.html", form=form, password_form=password_form), 400

        flash("Preferences updated.", "success")
        return redirect(url_for("auth.settings"))

    return render_template("auth/settings.html", form=form, password_form=password_form)


@auth_bp.post("/settings/password")
@login_required
def change_password():
    """Update the authenticated user's password."""
    form = SettingsForm(obj=current_user)
    password_form = ChangePasswordForm(prefix="pwd")
    if password_form.validate_on_submit():
        try:
            change_user_password(
                current_user,
                current_password=password_form.current_password.data,
                new_password=password_form.new_password.data,
            )
        except AuthServiceError as exc:
            flash(str(exc), "warning")
            return render_template("auth/settings.html", form=form, password_form=password_form), 400

        current_app.logger.info("User changed password: user_id=%s", current_user.id)
        flash("Your password has been updated.", "success")
        return redirect(url_for("auth.settings"))

    return render_template("auth/settings.html", form=form, password_form=password_form), 400
