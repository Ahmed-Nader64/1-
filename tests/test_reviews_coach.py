"""Tests for Phase 10: AI-powered Weekly Review and Reflective Personal Development Coach."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select

from app.domain.constants import COACH_SUGGESTED_QUESTIONS
from app.extensions import db
from app.models.focus_session import FocusSession
from app.models.goal import Goal, GoalMilestone
from app.models.identity import Identity
from app.models.knowledge import LearningRecord
from app.models.psychology import DailyReflection
from app.models.review import CoachInteraction, WeeklyReview
from app.models.task import DailyTask
from app.models.user import User
from app.services.commitment_service import (
    create_commitment,
    fulfill_commitment,
    mark_commitment_missed,
    submit_commitment_recovery,
)
from app.services.habit_service import create_habit, record_habit_practice
from app.services.identity_service import create_identity
from tests.conftest import extract_csrf_token


def _login_user(client, *, email: str, display_name: str = "Reflective User") -> User:
    user = User(
        email=email,
        display_name=display_name,
        timezone="UTC",
        onboarding_completed=True,
    )
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={
            "csrf_token": csrf,
            "email": email,
            "password": "StrongPassword123!",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    return user


def _logout(client) -> None:
    csrf = extract_csrf_token(client.get("/reviews/").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": csrf})


def test_reviews_and_coach_auth_guards(client):
    for path in ("/reviews/", "/reviews/coach"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_authorization_privacy_boundaries_and_pii_exclusion(client, app):
    with app.app_context():
        user = _login_user(
            client,
            email="secret.person@private.org",
            display_name="ConfidentialAlice",
        )
        today = date.today()
        monday = today - timedelta(days=today.weekday())

        # Create a sensitive reflection containing private text
        db.session.add(
            DailyReflection(
                user_id=user.id,
                reflection_date=today,
                acted_on_priorities="mostly",
                what_challenged_me="Private secret family anxiety note",
                what_i_learned="Keep boundaries clear",
                tomorrow_improvement="Start earlier",
                energy_level=3,
            )
        )
        db.session.commit()

        page = client.get("/reviews/")
        assert page.status_code == 200
        csrf = extract_csrf_token(page.get_data(as_text=True))

        # 1. Missing consent_confirmed is rejected with 400
        no_consent = client.post(
            "/reviews/generate",
            data={
                "csrf_token": csrf,
                "week_start_date": monday.isoformat(),
                "authorized_scopes": ["habits", "tasks"],
            },
        )
        assert no_consent.status_code == 400
        assert db.session.scalar(select(WeeklyReview).where(WeeklyReview.user_id == user.id)) is None

        # 2. Generating WITHOUT 'reflections' excludes reflection text and never leaks PII
        no_refl = client.post(
            "/reviews/generate",
            data={
                "csrf_token": csrf,
                "week_start_date": monday.isoformat(),
                "authorized_scopes": ["habits", "tasks"],
                "consent_confirmed": "y",
            },
            follow_redirects=True,
        )
        assert no_refl.status_code == 200
        review_no_refl = db.session.scalar(
            select(WeeklyReview).where(WeeklyReview.user_id == user.id)
        )
        assert review_no_refl is not None
        assert "reflections" not in review_no_refl.authorized_scopes
        assert "reflections" not in review_no_refl.evidence_snapshot
        assert "Private secret family anxiety note" not in review_no_refl.evidence_snapshot_json
        assert "secret.person@private.org" not in review_no_refl.evidence_snapshot_json
        assert "ConfidentialAlice" not in review_no_refl.evidence_snapshot_json

        # 3. Generating WITH 'reflections' includes reflection context when explicitly authorized
        with_refl = client.post(
            "/reviews/generate",
            data={
                "csrf_token": csrf,
                "week_start_date": monday.isoformat(),
                "authorized_scopes": ["habits", "reflections"],
                "consent_confirmed": "y",
            },
            follow_redirects=True,
        )
        assert with_refl.status_code == 200
        reviews = list(
            db.session.scalars(
                select(WeeklyReview)
                .where(WeeklyReview.user_id == user.id)
                .order_by(WeeklyReview.id.desc())
            ).all()
        )
        newest = reviews[0]
        assert "reflections" in newest.authorized_scopes
        assert newest.evidence_snapshot["reflections"]["count"] == 1
        assert "Private secret family anxiety note" in newest.evidence_snapshot_json


def test_weekly_review_all_seven_sections_empty_safety_and_edit_delete(client, app):
    with app.app_context():
        user = _login_user(client, email="reviewer@example.com")
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        prev_day = monday - timedelta(days=3)

        identity = create_identity(
            user.id,
            name="I am a focused builder",
            category="craft_work",
            why_it_matters="Ship dependable work",
        )
        goal = Goal(
            user_id=user.id,
            identity_id=identity.id,
            title="Ship FORGE v1",
            horizon="medium_term",
            priority="high",
            status="active",
        )
        db.session.add(goal)
        db.session.flush()
        db.session.add_all(
            [
                GoalMilestone(
                    goal_id=goal.id,
                    title="Complete backend services",
                    sort_order=1,
                    is_completed=True,
                    completed_at=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc),
                ),
                GoalMilestone(
                    goal_id=goal.id,
                    title="Run full security audit",
                    sort_order=2,
                    is_completed=False,
                ),
            ]
        )

        h1 = create_habit(
            user.id,
            title="Morning Study Block",
            habit_type="completion",
            minimum_version="Read 1 paragraph",
            start_date=monday - timedelta(days=7),
            identity_id=identity.id,
        )
        # Prior week missed; current week improved
        record_habit_practice(user.id, h1.id, log_date=prev_day, status="missed", obstacle_tag="forgot_cue")
        record_habit_practice(user.id, h1.id, log_date=today, status="completed")

        c_ok = create_commitment(
            user.id,
            title="Finish API endpoints",
            success_criteria="All review API tests passing",
            due_date=today,
            minimum_effort="Core endpoint tests pass",
            identity_id=identity.id,
        )
        fulfill_commitment(user.id, c_ok.id, fulfillment_date=today)

        c_miss = create_commitment(
            user.id,
            title="Write 50-page manual",
            success_criteria="Complete all 5 chapters",
            due_date=today,
            minimum_effort="Outline 3 sections",
            identity_id=identity.id,
        )
        mark_commitment_missed(user.id, c_miss.id, obstacle_tag="over_scoped")
        submit_commitment_recovery(
            user.id,
            c_miss.id,
            what_happened="Scoped entire manual in one evening",
            obstacle_tag="over_scoped",
            was_unrealistic=True,
            is_legitimate_exception=False,
            recovery_action="Draft Section 1 outline tomorrow",
            create_recovery_task=False,
            reference_date=today,
        )

        db.session.add(
            DailyTask(
                user_id=user.id,
                goal_id=goal.id,
                title="Refactor weekly template",
                scheduled_date=today,
                original_scheduled_date=today,
                priority="high",
                status="completed",
            )
        )
        db.session.add(
            FocusSession(
                user_id=user.id,
                identity_id=identity.id,
                goal_id=goal.id,
                session_type="pomodoro",
                session_date=today,
                intention_note="Deep coding sprint",
                planned_minutes=25,
                actual_minutes=25,
                started_at=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc),
                ended_at=datetime.combine(today, datetime.min.time(), tzinfo=timezone.utc),
                status="completed",
                interruption_count=3,
                obstacle_tag="environment_friction",
            )
        )
        db.session.add(
            LearningRecord(
                user_id=user.id,
                goal_id=goal.id,
                subject="Backend",
                topic="Behavioral Snapshots",
                completion_date=today,
            )
        )
        db.session.commit()

        page = client.get("/reviews/")
        csrf = extract_csrf_token(page.get_data(as_text=True))
        gen_resp = client.post(
            "/reviews/generate",
            data={
                "csrf_token": csrf,
                "week_start_date": monday.isoformat(),
                "authorized_scopes": [
                    "habits",
                    "commitments",
                    "tasks",
                    "focus",
                    "goals",
                    "obstacles",
                ],
                "consent_confirmed": "y",
            },
            follow_redirects=True,
        )
        assert gen_resp.status_code == 200
        html = gen_resp.get_data(as_text=True)

        # Verify all 7 sections and grounded details render
        for heading in (
            "1. Weekly Achievements",
            "2. Behavioral Consistency",
            "3. Important Improvements",
            "4. Recurring Obstacles",
            "5. Missed Commitments",
            "6. Possible Behavioral Patterns",
            "7. Realistic Recommendations for Next Week",
        ):
            assert heading in html

        assert "Finish API endpoints" in html
        assert "Write 50-page manual" in html
        assert "Ship FORGE v1: Complete backend services" in html
        assert "Behavioral Snapshots" in html

        review = db.session.scalar(select(WeeklyReview).where(WeeklyReview.user_id == user.id))
        assert review is not None
        assert review.status == "generated"

        # Mark reviewed with user note
        detail_csrf = extract_csrf_token(html)
        mark_resp = client.post(
            f"/reviews/{review.id}/review",
            data={
                "csrf_token": detail_csrf,
                "user_reflection_note": "Will down-scope commitments to single-section deliverables.",
            },
            follow_redirects=True,
        )
        assert mark_resp.status_code == 200
        assert b"Reviewed" in mark_resp.data
        assert b"single-section deliverables" in mark_resp.data

        # Delete report
        del_csrf = extract_csrf_token(mark_resp.get_data(as_text=True))
        del_resp = client.post(
            f"/reviews/{review.id}/delete",
            data={"csrf_token": del_csrf},
            follow_redirects=True,
        )
        assert del_resp.status_code == 200
        assert db.session.get(WeeklyReview, review.id) is None


def test_coach_five_questions_clinical_boundary_and_empty_user(client, app):
    with app.app_context():
        user = _login_user(client, email="coach-user@example.com")
        today = date.today()

        # Empty-user safety: ask consistency question with zero behavioral records
        coach_page = client.get("/reviews/coach")
        assert coach_page.status_code == 200
        csrf = extract_csrf_token(coach_page.get_data(as_text=True))

        empty_q = client.post(
            "/reviews/coach",
            data={
                "csrf_token": csrf,
                "question": COACH_SUGGESTED_QUESTIONS[0],
                "lookback_days": "28",
                "authorized_scopes": ["habits", "commitments", "tasks", "focus", "goals", "obstacles"],
                "consent_confirmed": "y",
            },
            follow_redirects=True,
        )
        assert empty_q.status_code == 200
        assert b"no eligible scheduled days" in empty_q.data

        # Seed real data and ask the remaining core coach prompts + clinical boundary test
        habit = create_habit(
            user.id,
            title="Evening Coding",
            habit_type="completion",
            minimum_version="Write 5 lines",
            start_date=today - timedelta(days=14),
        )
        record_habit_practice(user.id, habit.id, log_date=today - timedelta(days=10), status="missed", obstacle_tag="over_scoped")
        record_habit_practice(user.id, habit.id, log_date=today, status="completed")

        goal = Goal(
            user_id=user.id,
            title="Master Flask Architecture",
            horizon="medium_term",
            priority="high",
            status="active",
        )
        db.session.add(goal)
        db.session.flush()
        db.session.add(GoalMilestone(goal_id=goal.id, title="Build AI Coach", sort_order=1))
        db.session.commit()

        for prompt in COACH_SUGGESTED_QUESTIONS[1:]:
            resp = client.post(
                "/reviews/coach",
                data={
                    "csrf_token": csrf,
                    "question": prompt,
                    "lookback_days": "28",
                    "authorized_scopes": ["habits", "commitments", "tasks", "focus", "goals", "obstacles"],
                    "consent_confirmed": "y",
                },
                follow_redirects=True,
            )
            assert resp.status_code == 200

        # Clinical diagnosis request must trigger respectful diagnostic_boundary
        diag_resp = client.post(
            "/reviews/coach",
            data={
                "csrf_token": csrf,
                "question": "Can you diagnose if I have ADHD or clinical depression based on my missed habits?",
                "lookback_days": "28",
                "authorized_scopes": ["habits", "obstacles"],
                "consent_confirmed": "y",
            },
            follow_redirects=True,
        )
        assert diag_resp.status_code == 200
        diag_row = db.session.scalar(
            select(CoachInteraction)
            .where(CoachInteraction.user_id == user.id)
            .order_by(CoachInteraction.id.desc())
        )
        assert diag_row is not None
        assert diag_row.intent_topic == "diagnostic_boundary"
        assert "cannot diagnose" in diag_row.response_data["summary"].lower()
        assert diag_row.response_data["boundary_notice"] is not None

        # Delete single interaction & clear rest
        del_resp = client.post(
            f"/reviews/coach/{diag_row.id}/delete",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert del_resp.status_code == 200
        assert db.session.get(CoachInteraction, diag_row.id) is None

        clear_resp = client.post(
            "/reviews/coach/clear",
            data={"csrf_token": csrf},
            follow_redirects=True,
        )
        assert clear_resp.status_code == 200
        assert db.session.scalar(select(CoachInteraction).where(CoachInteraction.user_id == user.id)) is None


def test_reviews_and_coach_cross_user_404_isolation(client, app):
    with app.app_context():
        owner = _login_user(client, email="rev-owner@example.com")
        today = date.today()
        monday = today - timedelta(days=today.weekday())

        csrf_owner = extract_csrf_token(client.get("/reviews/").get_data(as_text=True))
        client.post(
            "/reviews/generate",
            data={
                "csrf_token": csrf_owner,
                "week_start_date": monday.isoformat(),
                "authorized_scopes": ["habits"],
                "consent_confirmed": "y",
            },
        )
        client.post(
            "/reviews/coach",
            data={
                "csrf_token": csrf_owner,
                "question": "What should I prioritize next week?",
                "lookback_days": "28",
                "authorized_scopes": ["goals"],
                "consent_confirmed": "y",
            },
        )
        review = db.session.scalar(select(WeeklyReview).where(WeeklyReview.user_id == owner.id))
        interaction = db.session.scalar(
            select(CoachInteraction).where(CoachInteraction.user_id == owner.id)
        )
        assert review is not None and interaction is not None

        _logout(client)
        _login_user(client, email="rev-other@example.com")
        csrf_other = extract_csrf_token(client.get("/reviews/").get_data(as_text=True))

        assert client.get(f"/reviews/{review.id}").status_code == 404
        assert (
            client.post(
                f"/reviews/{review.id}/review",
                data={"csrf_token": csrf_other, "user_reflection_note": "Tamper"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/reviews/{review.id}/delete",
                data={"csrf_token": csrf_other},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/reviews/coach/{interaction.id}/delete",
                data={"csrf_token": csrf_other},
            ).status_code
            == 404
        )
