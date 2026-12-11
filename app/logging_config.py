"""Logging configuration for FORGE."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask


def configure_logging(app: Flask) -> None:
    """Configure console and rotating file logging for the Flask application."""
    log_level_name = str(app.config.get("LOG_LEVEL", "INFO")).upper()
    log_level = getattr(logging, log_level_name, logging.INFO)

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Clear default Flask handlers to prevent duplicate log lines on reload
    app.logger.handlers.clear()
    app.logger.setLevel(log_level)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(log_level)
    stream_handler.setFormatter(formatter)
    app.logger.addHandler(stream_handler)

    if not app.testing and app.config.get("LOG_TO_FILE", False):
        try:
            log_dir = Path(app.config["LOG_DIR"])
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_dir / "forge.log",
                maxBytes=2 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setLevel(log_level)
            file_handler.setFormatter(formatter)
            app.logger.addHandler(file_handler)
        except OSError:
            app.logger.warning("Unable to initialize file logging; continuing with console output.")

    app.logger.propagate = False
    app.logger.info("FORGE logging initialized (level=%s, testing=%s)", log_level_name, app.testing)
