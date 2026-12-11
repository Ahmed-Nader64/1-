"""Shared pytest fixtures for FORGE tests."""

from __future__ import annotations

import re

import pytest

from app import create_app
from app.extensions import db


@pytest.fixture()
def app():
    """Create a fresh application and clean database schema for each test."""
    flask_app = create_app("testing")
    with flask_app.app_context():
        db.create_all()
        yield flask_app
        db.session.remove()
        db.drop_all()


@pytest.fixture()
def client(app):
    """Return a Flask test client bound to the test app."""
    return app.test_client()


def extract_csrf_token(html: str) -> str:
    """Extract CSRF token from a rendered HTML page meta tag or hidden input."""
    meta_match = re.search(r'<meta\s+name="csrf-token"\s+content="([^"]+)"', html)
    if meta_match:
        return meta_match.group(1)
    input_match = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', html)
    if input_match:
        return input_match.group(1)
    raise AssertionError("CSRF token not found in rendered HTML.")
