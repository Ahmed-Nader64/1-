"""Integration tests verifying Alembic migrations execute cleanly up and down."""

from __future__ import annotations

from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

from app import create_app
from app.extensions import db


def test_initial_migration_upgrade_and_downgrade(tmp_path, monkeypatch):
    db_file = tmp_path / "migration_test.sqlite"
    monkeypatch.setenv("TEST_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")

    expected_tables = {
        "users",
        "identities",
        "onboarding_profiles",
        "habits",
        "habit_schedules",
        "habit_revisions",
        "habit_stacks",
        "habit_logs",
        "mastery_evidence",
        "goals",
        "goal_milestones",
        "goal_habits",
        "skills",
        "goal_skills",
        "skill_assessments",
        "focus_sessions",
        "learning_records",
        "personal_commitments",
        "commitment_recoveries",
        "daily_tasks",
        "self_efficacy_records",
        "implementation_intentions",
        "discomfort_challenges",
        "daily_reflections",
        "weekly_reviews",
        "coach_interactions",
        "auth_rate_limit_attempts",
    }

    mig_app = create_app("testing")
    with mig_app.app_context():
        upgrade()
        tables = set(inspect(db.engine).get_table_names())
        assert expected_tables.issubset(tables)

        downgrade(revision="base")
        tables_after_down = set(inspect(db.engine).get_table_names())
        for table_name in expected_tables:
            assert table_name not in tables_after_down

        upgrade()
        tables_reapplied = set(inspect(db.engine).get_table_names())
        assert expected_tables.issubset(tables_reapplied)
        db.session.remove()
        db.engine.dispose()


def test_all_tables_compile_for_postgresql_dialect(app):
    """Compile every mapped table and index against the PostgreSQL DDL dialect."""
    pg_dialect = postgresql.dialect()
    with app.app_context():
        assert len(db.metadata.sorted_tables) >= 27
        for table in db.metadata.sorted_tables:
            ddl = str(CreateTable(table).compile(dialect=pg_dialect))
            assert f"CREATE TABLE {table.name}" in ddl
            for idx in table.indexes:
                idx_ddl = str(CreateIndex(idx).compile(dialect=pg_dialect))
                assert "CREATE INDEX" in idx_ddl or "CREATE UNIQUE INDEX" in idx_ddl
