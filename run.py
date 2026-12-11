"""WSGI and Flask CLI entry point for FORGE."""

from __future__ import annotations

import os

from app import create_app

app = create_app(os.environ.get("APP_CONFIG"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)))
