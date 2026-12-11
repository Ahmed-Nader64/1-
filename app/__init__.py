"""Application factory for FORGE."""

from __future__ import annotations

import os
from datetime import datetime, timezone

from flask import Flask, jsonify, redirect, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from app.extensions import csrf, db, login_manager, migrate
from app.logging_config import configure_logging
from config import CONFIG_MAP


def create_app(config_name: str | None = None) -> Flask:
    """Create and configure a Flask application instance."""
    resolved_env = (config_name or os.environ.get("APP_CONFIG") or "development").lower()
    if resolved_env not in CONFIG_MAP:
        raise ValueError(
            f"Unknown configuration '{resolved_env}'. Expected one of: {', '.join(CONFIG_MAP)}"
        )

    config_obj = CONFIG_MAP[resolved_env]()
    config_obj.validate()

    app = Flask(__name__)
    app.config.from_object(config_obj)

    if app.config.get("TRUST_PROXY_HEADERS"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    configure_logging(app)
    _init_extensions(app)
    _register_models()
    _register_blueprints(app)
    _register_context_processors(app)
    _register_security_headers(app)

    from app.routes.errors import register_error_handlers

    register_error_handlers(app)

    return app


def _init_extensions(app: Flask) -> None:
    """Bind SQLAlchemy, Flask-Migrate, Flask-Login, and CSRF protection."""
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please sign in to access your FORGE workspace."
    login_manager.login_message_category = "info"
    login_manager.session_protection = "strong"

    from app.models.user import User

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        try:
            return db.session.get(User, int(user_id))
        except (TypeError, ValueError):
            return None

    @login_manager.unauthorized_handler
    def handle_unauthorized():
        if request.path.startswith("/api/"):
            return jsonify({"error": "unauthorized", "message": "Authentication required."}), 401
        return redirect(url_for("auth.login", next=request.full_path.rstrip("?")))


def _register_models() -> None:
    """Import SQLAlchemy models so Alembic detects all mapped tables."""
    import app.models  # noqa: F401


def _register_blueprints(app: Flask) -> None:
    """Register application blueprints."""
    from app.api.analytics_api import analytics_api_bp
    from app.api.focus_api import focus_api_bp
    from app.api.today_api import today_api_bp
    from app.routes.analytics import analytics_bp
    from app.routes.auth import auth_bp
    from app.routes.commitments import commitments_bp
    from app.routes.focus import focus_bp
    from app.routes.goals import goals_bp
    from app.routes.habits import habits_bp
    from app.routes.identities import identities_bp
    from app.routes.knowledge import knowledge_bp
    from app.routes.main import main_bp
    from app.routes.onboarding import onboarding_bp
    from app.routes.psychology import psychology_bp
    from app.routes.reviews import reviews_bp
    from app.routes.tasks import tasks_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(identities_bp)
    app.register_blueprint(habits_bp)
    app.register_blueprint(commitments_bp)
    app.register_blueprint(onboarding_bp)
    app.register_blueprint(tasks_bp)
    app.register_blueprint(goals_bp)
    app.register_blueprint(psychology_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(focus_bp)
    app.register_blueprint(knowledge_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(today_api_bp)
    app.register_blueprint(analytics_api_bp)
    app.register_blueprint(focus_api_bp)


def _register_context_processors(app: Flask) -> None:
    """Inject shared template variables across all Jinja views."""
    from app.domain.constants import (
        AI_DATA_SCOPE_LABELS,
        CHALLENGE_STATUS_LABELS,
        COMMITMENT_FREQUENCY_LABELS,
        COMMITMENT_PERIOD_LABELS,
        COMMITMENT_STATUS_LABELS,
        COMMON_CHALLENGE_LABELS,
        DEVELOPMENT_AREA_LABELS,
        EVALUATED_HABIT_STATE_LABELS,
        EVIDENCE_SOURCE_LABELS,
        EXPERIENCED_DIFFICULTY_LABELS,
        FOCUS_SESSION_TYPE_LABELS,
        GOAL_HORIZON_LABELS,
        GOAL_HORIZON_SHORT_LABELS,
        GOAL_PRIORITY_LABELS,
        GOAL_STATUS_LABELS,
        HABIT_DIFFICULTY_LABELS,
        HABIT_LOG_STATUS_LABELS,
        HABIT_REVISION_TYPE_LABELS,
        HABIT_SCHEDULE_LABELS,
        HABIT_STATUS_LABELS,
        HABIT_TYPE_LABELS,
        IDENTITY_CATEGORY_LABELS,
        IDENTITY_STATUS_LABELS,
        INTENTION_STATUS_LABELS,
        OBSTACLE_TAG_LABELS,
        PRIORITY_ALIGNMENT_LABELS,
        SELF_EFFICACY_TYPE_LABELS,
        SKILL_LEVEL_LABELS,
        TASK_PRIORITY_LABELS,
        TASK_STATUS_LABELS,
        color_slug_for_hex,
    )
    from app.services.timezone_service import to_local_datetime

    @app.context_processor
    def inject_globals() -> dict:
        return {
            "app_name": "FORGE",
            "current_year": datetime.now(timezone.utc).year,
            "color_slug_for_hex": color_slug_for_hex,
            "to_local_datetime": to_local_datetime,
            "category_labels": IDENTITY_CATEGORY_LABELS,
            "identity_status_labels": IDENTITY_STATUS_LABELS,
            "habit_schedule_labels": HABIT_SCHEDULE_LABELS,
            "habit_type_labels": HABIT_TYPE_LABELS,
            "habit_difficulty_labels": HABIT_DIFFICULTY_LABELS,
            "habit_status_labels": HABIT_STATUS_LABELS,
            "habit_log_status_labels": HABIT_LOG_STATUS_LABELS,
            "evaluated_state_labels": EVALUATED_HABIT_STATE_LABELS,
            "experienced_difficulty_labels": EXPERIENCED_DIFFICULTY_LABELS,
            "habit_revision_labels": HABIT_REVISION_TYPE_LABELS,
            "obstacle_tag_labels": OBSTACLE_TAG_LABELS,
            "evidence_source_labels": EVIDENCE_SOURCE_LABELS,
            "development_area_labels": DEVELOPMENT_AREA_LABELS,
            "challenge_labels": COMMON_CHALLENGE_LABELS,
            "task_priority_labels": TASK_PRIORITY_LABELS,
            "task_status_labels": TASK_STATUS_LABELS,
            "commitment_status_labels": COMMITMENT_STATUS_LABELS,
            "commitment_frequency_labels": COMMITMENT_FREQUENCY_LABELS,
            "commitment_period_labels": COMMITMENT_PERIOD_LABELS,
            "self_efficacy_type_labels": SELF_EFFICACY_TYPE_LABELS,
            "intention_status_labels": INTENTION_STATUS_LABELS,
            "challenge_status_labels": CHALLENGE_STATUS_LABELS,
            "priority_alignment_labels": PRIORITY_ALIGNMENT_LABELS,
            "focus_session_type_labels": FOCUS_SESSION_TYPE_LABELS,
            "goal_horizon_labels": GOAL_HORIZON_LABELS,
            "goal_horizon_short_labels": GOAL_HORIZON_SHORT_LABELS,
            "goal_status_labels": GOAL_STATUS_LABELS,
            "goal_priority_labels": GOAL_PRIORITY_LABELS,
            "skill_level_labels": SKILL_LEVEL_LABELS,
            "ai_data_scope_labels": AI_DATA_SCOPE_LABELS,
        }


def _register_security_headers(app: Flask) -> None:
    """Attach defensive HTTP security headers to every response."""
    csp_policy = (
        "default-src 'self'; "
        "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
        "script-src 'self' https://cdn.jsdelivr.net; "
        "font-src 'self' https://cdn.jsdelivr.net; "
        "img-src 'self' data:; "
        "base-uri 'self'; "
        "form-action 'self'; "
        "frame-ancestors 'none'"
    )

    @app.after_request
    def apply_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if app.config.get("SESSION_COOKIE_SECURE"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        response.headers.setdefault("Content-Security-Policy", csp_policy)
        return response
