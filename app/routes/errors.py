"""Centralized HTTP error handlers returning HTML or JSON cleanly."""

from __future__ import annotations

from flask import Flask, jsonify, render_template, request
from flask_wtf.csrf import CSRFError

from app.extensions import db


def _wants_json_response() -> bool:
    """Return True for API routes or explicit JSON Accept headers."""
    if request.path.startswith("/api/"):
        return True
    best = request.accept_mimetypes.best_match(["application/json", "text/html"])
    return (
        best == "application/json"
        and request.accept_mimetypes[best] > request.accept_mimetypes["text/html"]
    )


def register_error_handlers(app: Flask) -> None:
    """Attach 400, 403, 404, 500, and CSRF error handlers to the app."""

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error: CSRFError):
        app.logger.warning("CSRF validation failed on %s: %s", request.path, error.description)
        if _wants_json_response():
            return jsonify({"error": "csrf_error", "message": error.description}), 400
        return render_template("errors/400.html", message="Your session token expired. Please try again."), 400

    @app.errorhandler(400)
    def bad_request(error):
        if _wants_json_response():
            return jsonify({"error": "bad_request", "message": "Invalid request."}), 400
        return render_template("errors/400.html", message="Invalid request."), 400

    @app.errorhandler(403)
    def forbidden(error):
        if _wants_json_response():
            return jsonify({"error": "forbidden", "message": "You do not have access to this resource."}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(error):
        if _wants_json_response():
            return jsonify({"error": "not_found", "message": "Resource not found."}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def payload_too_large(error):
        msg = "Request payload is too large (maximum 1 MB)."
        if _wants_json_response():
            return jsonify({"error": "payload_too_large", "message": msg}), 413
        return render_template("errors/400.html", message=msg), 413

    @app.errorhandler(429)
    def too_many_requests(error):
        msg = "Too many attempts. Please wait a few minutes and try again."
        if _wants_json_response():
            return jsonify({"error": "rate_limit_exceeded", "message": msg}), 429
        return render_template("errors/429.html", message=msg), 429

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        app.logger.exception("Unhandled internal server error on %s", request.path)
        if _wants_json_response():
            return jsonify({"error": "internal_server_error", "message": "An unexpected error occurred."}), 500
        return render_template("errors/500.html"), 500
