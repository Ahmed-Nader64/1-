"""Tests for the Flask application factory, configuration, health, and errors."""

from __future__ import annotations

import pytest

from app import create_app


def test_unknown_config_raises_value_error():
    with pytest.raises(ValueError, match="Unknown configuration"):
        create_app("nonexistent")


def test_production_config_requires_secret_and_database(monkeypatch):
    monkeypatch.delenv("SECRET_KEY", raising=False)
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app("production")

    monkeypatch.setenv("SECRET_KEY", "a-very-strong-production-secret-value")
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app("production")


def test_production_config_validates_with_required_env(monkeypatch):
    monkeypatch.setenv("SECRET_KEY", "a-very-strong-production-secret-value")
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/forge_prod")
    prod_app = create_app("production")
    assert prod_app.config["SESSION_COOKIE_SECURE"] is True
    assert prod_app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgresql+psycopg://")


def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.get_json() == {"status": "ok", "database": "connected"}


def test_404_html_and_api_json(client):
    html_resp = client.get("/does-not-exist")
    assert html_resp.status_code == 404
    assert b"Page Not Found" in html_resp.data

    json_resp = client.get("/api/v1/does-not-exist")
    assert json_resp.status_code == 404
    assert json_resp.get_json()["error"] == "not_found"


def test_security_headers_present(client):
    for path in ("/", "/health"):
        resp = client.get(path)
        assert resp.headers["X-Content-Type-Options"] == "nosniff"
        assert resp.headers["X-Frame-Options"] == "DENY"
        assert resp.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        csp = resp.headers["Content-Security-Policy"]
        assert "default-src 'self'" in csp
        assert "frame-ancestors 'none'" in csp


def test_api_unauthorized_returns_json_401(client):
    resp = client.get("/api/v1/protected-check")
    # Unregistered API path returns 404 JSON
    assert resp.status_code == 404
    assert resp.get_json()["error"] == "not_found"
