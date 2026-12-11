"""End-to-end production-readiness tests covering security, journeys, timezones, isolation, and A11y."""

from __future__ import annotations

import json
import threading
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from flask import session as flask_session
from sqlalchemy import select

from app import create_app
from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.goal import Goal
from app.models.habit import Habit, HabitLog
from app.models.identity import Identity
from app.models.psychology import DailyReflection
from app.models.review import CoachInteraction, WeeklyReview
from app.models.skill import Skill
from app.models.task import DailyTask
from app.models.user import User
from app.services import rate_limit
from app.services.habit_service import record_habit_practice, reschedule_habit
from app.services.timezone_service import local_today
from tests.conftest import extract_csrf_token


def _register_via_web(client, *, email: str, display_name: str, timezone_name: str = "UTC") -> User:
    reg_html = client.get("/register").get_data(as_text=True)
    csrf = extract_csrf_token(reg_html)
    resp = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "email": email,
            "display_name": display_name,
            "timezone": timezone_name,
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    user = db.session.scalar(select(User).where(User.email == email))
    assert user is not None
    return user


def _logout(client) -> None:
    html = client.get("/today").get_data(as_text=True)
    csrf = extract_csrf_token(html)
    client.post("/logout", data={"csrf_token": csrf})


def test_full_end_to_end_user_journey_and_accessibility_landmarks(client, app):
    """Exercise every major FORGE module in sequence for one registered user."""
    with app.app_context():
        user = _register_via_web(
            client,
            email="e2e-journey@example.com",
            display_name="E2E Builder",
            timezone_name="America/New_York",
        )
        # Skip onboarding cleanly to reach dashboard & verify navbar + A11y landmarks
        onboard_html = client.get("/onboarding/step/1").get_data(as_text=True)
        csrf = extract_csrf_token(onboard_html)
        dash = client.post("/onboarding/skip", data={"csrf_token": csrf}, follow_redirects=True)
        assert dash.status_code == 200
        dash_html = dash.get_data(as_text=True)
        assert 'href="#main-content"' in dash_html
        assert 'id="main-content"' in dash_html
        assert "Direction" in dash_html
        assert "Insights" in dash_html
        assert "/reviews/coach" in dash_html
        assert "/goals/" in dash_html

        today = local_today(user.timezone)
        csrf = extract_csrf_token(dash_html)

        # 1. Logout & Login verification
        client.post("/logout", data={"csrf_token": csrf})
        login_html = client.get("/login").get_data(as_text=True)
        login_csrf = extract_csrf_token(login_html)
        login_resp = client.post(
            "/login",
            data={
                "csrf_token": login_csrf,
                "email": "e2e-journey@example.com",
                "password": "StrongPassword123!",
            },
            follow_redirects=True,
        )
        assert login_resp.status_code == 200
        csrf = extract_csrf_token(login_resp.get_data(as_text=True))

        # 2. Identity creation
        id_resp = client.post(
            "/identities/new",
            data={
                "csrf_token": csrf,
                "name": "I am a reliable engineer",
                "category": "craft_work",
                "description": "Deliver clean tested software.",
                "why_it_matters": "Reliability creates trust.",
                "color_hex": "#1E40AF",
                "status": "active",
            },
            follow_redirects=True,
        )
        assert id_resp.status_code == 200
        identity = db.session.scalar(select(Identity).where(Identity.user_id == user.id))
        assert identity is not None

        # 3. Habit creation & Today API tracking
        hab_resp = client.post(
            "/habits/new",
            data={
                "csrf_token": csrf,
                "title": "Write daily unit tests",
                "category": "craft_work",
                "identity_id": str(identity.id),
                "habit_type": "completion",
                "schedule_type": "daily",
                "start_date": (today - timedelta(days=2)).isoformat(),
                "minimum_version": "Write 1 assertion",
                "difficulty": "easy",
            },
            follow_redirects=True,
        )
        assert hab_resp.status_code == 200
        habit = db.session.scalar(select(Habit).where(Habit.user_id == user.id))
        assert habit is not None

        track_resp = client.put(
            f"/api/v1/today/habits/{habit.id}/logs/{today.isoformat()}",
            headers={"X-CSRFToken": csrf},
            json={"status": "completed", "note": "Verified full flow"},
        )
        assert track_resp.status_code == 200
        assert db.session.scalar(select(HabitLog).where(HabitLog.habit_id == habit.id)) is not None

        # 4. Commitment creation & fulfillment
        comm_resp = client.post(
            "/commitments/new",
            data={
                "csrf_token": csrf,
                "title": "Ship release checklist",
                "success_criteria": "Checklist reviewed",
                "due_date": today.isoformat(),
                "minimum_effort": "Draft outline",
                "frequency": "one_time",
                "identity_id": str(identity.id),
            },
            follow_redirects=True,
        )
        assert comm_resp.status_code == 200
        commitment = db.session.scalar(
            select(PersonalCommitment).where(PersonalCommitment.user_id == user.id)
        )
        assert commitment is not None
        client.post(
            f"/commitments/{commitment.id}/fulfill",
            data={"csrf_token": csrf, "outcome_note": "Done"},
            follow_redirects=True,
        )

        # 5. Live Focus session start & complete
        f_start = client.post(
            "/api/v1/focus/start",
            headers={"X-CSRFToken": csrf},
            json={
                "session_type": "pomodoro",
                "planned_minutes": 25,
                "intention_note": "Production audit",
                "identity_id": identity.id,
                "habit_id": habit.id,
            },
        )
        assert f_start.status_code == 201
        sess_id = f_start.get_json()["session"]["id"]
        f_end = client.post(
            f"/api/v1/focus/{sess_id}/finish",
            headers={"X-CSRFToken": csrf},
            json={"status": "completed", "actual_minutes": 25},
        )
        assert f_end.status_code == 200

        # 6. Daily Reflection
        refl_resp = client.post(
            "/growth/reflections",
            data={
                "csrf_token": csrf,
                "reflection_date": today.isoformat(),
                "acted_on_priorities": "yes",
                "what_challenged_me": "Keeping scope tight",
                "what_i_learned": "Eager loading simplifies scaling",
                "accomplished_despite_resistance": "Completed full audit",
                "tomorrow_improvement": "Start morning focus block early",
                "energy_level": "4",
            },
            follow_redirects=True,
        )
        assert refl_resp.status_code == 200
        assert db.session.scalar(select(DailyReflection).where(DailyReflection.user_id == user.id)) is not None

        # 7. Goal creation with milestone
        goal_resp = client.post(
            "/goals/new",
            data={
                "csrf_token": csrf,
                "title": "Launch FORGE v1 to Render",
                "horizon": "short_term",
                "category": "craft_work",
                "priority": "high",
                "status": "active",
                "identity_id": str(identity.id),
                "initial_milestones": "Harden security\nDeploy to Render",
            },
            follow_redirects=True,
        )
        assert goal_resp.status_code == 200
        goal = db.session.scalar(select(Goal).where(Goal.user_id == user.id))
        assert goal is not None and len(goal.milestones) == 2

        # 8. Analytics calculation reflects real data
        analytics_resp = client.get("/api/v1/analytics/overview?range=7d")
        assert analytics_resp.status_code == 200
        adata = analytics_resp.get_json()["data"]
        assert adata["indicators"]["habit_consistency"]["show_ups"] >= 1
        assert adata["indicators"]["focus_time"]["total_minutes"] == 25
        assert adata["indicators"]["commitment_fulfillment"]["fulfilled"] == 1


def test_cross_user_privacy_across_all_modules(client, app):
    """Ensure User B receives 404 (or zero leaks) on every private endpoint for User A's records."""
    with app.app_context():
        owner = _register_via_web(client, email="priv-a@example.com", display_name="OwnerA")
        ident = Identity(user_id=owner.id, name="Owner Secret Identity")
        db.session.add(ident)
        db.session.flush()
        habit = Habit(
            user_id=owner.id,
            identity_id=ident.id,
            title="Owner Habit",
            minimum_version="1m",
            start_date=date.today(),
        )
        goal = Goal(user_id=owner.id, title="Owner Goal", status="active")
        task = DailyTask(
            user_id=owner.id,
            title="Owner Task",
            scheduled_date=date.today(),
            original_scheduled_date=date.today(),
        )
        comm = PersonalCommitment(
            user_id=owner.id,
            title="Owner Promise",
            success_criteria="Done",
            due_date=date.today(),
            original_due_date=date.today(),
        )
        skill = Skill(user_id=owner.id, name="Owner Skill")
        db.session.add_all([habit, goal, task, comm, skill])
        db.session.commit()
        _logout(client)

        _register_via_web(client, email="priv-b@example.com", display_name="IntruderB")
        csrf_b = extract_csrf_token(client.get("/today").get_data(as_text=True))

        assert client.get(f"/identities/{ident.id}").status_code == 404
        assert client.get(f"/habits/{habit.id}").status_code == 404
        assert client.get(f"/tasks/{task.id}/edit").status_code == 404
        assert client.get(f"/commitments/{comm.id}").status_code == 404
        assert client.get(f"/goals/{goal.id}").status_code == 404
        assert client.get(f"/goals/skills/{skill.id}").status_code == 404

        assert (
            client.post(f"/tasks/{task.id}/delete", data={"csrf_token": csrf_b}).status_code == 404
        )
        assert (
            client.put(
                f"/api/v1/today/habits/{habit.id}/logs/{date.today().isoformat()}",
                headers={"X-CSRFToken": csrf_b},
                json={"status": "completed"},
            ).status_code
            == 404
        )


def test_login_rate_limiting_session_fixation_and_production_headers(monkeypatch):
    """Verify rate limiting (429), session fixation clearing, ProxyFix, HSTS, and 1MB limit."""
    rate_limit.reset_all()
    monkeypatch.setenv("SECRET_KEY", "x" * 64)
    monkeypatch.setenv("DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("AUTH_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "3")
    monkeypatch.setenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "300")
    monkeypatch.setenv("LOG_TO_FILE", "false")

    prod_app = create_app("production")
    prod_app.config["TESTING"] = False
    client = prod_app.test_client()

    with prod_app.app_context():
        db.create_all()
        u = User(email="ratelimit@example.com", display_name="RL", onboarding_completed=True)
        u.set_password("CorrectPass123!")
        db.session.add(u)
        db.session.commit()

        # Verify security headers over HTTPS (via Render ProxyFix headers)
        hdr_resp = client.get("https://localhost/login", headers={"X-Forwarded-Proto": "https"})
        assert hdr_resp.status_code == 200
        assert hdr_resp.headers.get("Strict-Transport-Security") == "max-age=31536000; includeSubDomains"
        assert hdr_resp.headers.get("Permissions-Policy") == "camera=(), microphone=(), geolocation=()"

        csrf = extract_csrf_token(hdr_resp.get_data(as_text=True))

        # Plant pre-auth session marker AFTER initial GET over HTTPS so Secure cookie + csrf_token stay paired
        with client.session_transaction(base_url="https://localhost") as sess:
            sess["pre_auth_fixation"] = "stale-value"

        https_headers = {
            "X-Forwarded-Proto": "https",
            "Referer": "https://localhost/login",
        }

        # 3 bad login attempts return 401; 4th triggers 429 rate limit
        for _ in range(3):
            bad = client.post(
                "https://localhost/login",
                data={"csrf_token": csrf, "email": "ratelimit@example.com", "password": "wrong"},
                headers=https_headers,
            )
            assert bad.status_code == 401

        blocked = client.post(
            "https://localhost/login",
            data={"csrf_token": csrf, "email": "ratelimit@example.com", "password": "CorrectPass123!"},
            headers=https_headers,
        )
        assert blocked.status_code == 429
        assert b"Too many attempts" in blocked.data

        # After reset, valid login clears pre-auth session keys
        rate_limit.reset_all()
        good = client.post(
            "https://localhost/login",
            data={"csrf_token": csrf, "email": "ratelimit@example.com", "password": "CorrectPass123!"},
            headers=https_headers,
            follow_redirects=False,
        )
        assert good.status_code == 302
        with client.session_transaction(base_url="https://localhost") as sess:
            assert "pre_auth_fixation" not in sess

        # Clean up in-memory state
        assert prod_app.config["MAX_CONTENT_LENGTH"] == 1024 * 1024
        rate_limit.reset_all()


def test_timezone_boundaries_and_historical_schedule_integrity(app):
    """Verify timezone rollover calculations and historical schedule preservation."""
    with app.app_context():
        fixed_utc = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
        assert local_today("Pacific/Kiritimati", now_utc=fixed_utc) == date(2026, 12, 12)
        assert local_today("Pacific/Honolulu", now_utc=fixed_utc) == date(2026, 12, 11)

        user = User(email="hist@example.com", display_name="History", timezone="UTC")
        user.set_password("StrongPassword123!")
        db.session.add(user)
        db.session.flush()

        habit = Habit(
            user_id=user.id,
            title="Historical Habit",
            minimum_version="1m",
            schedule_type="daily",
            start_date=date(2026, 12, 1),
        )
        db.session.add(habit)
        db.session.commit()
        record_habit_practice(
            user.id,
            habit.id,
            log_date=date(2026, 12, 2),
            status="completed",
            note="Kept even after schedule change",
        )

        # Reschedule starting Dec 10; historical Dec 2 log remains intact
        reschedule_habit(
            user.id,
            habit.id,
            schedule_type="times_per_week",
            times_per_week=3,
            effective_from=date(2026, 12, 10),
        )
        old_log = db.session.scalar(
            select(HabitLog).where(HabitLog.habit_id == habit.id, HabitLog.log_date == date(2026, 12, 2))
        )
        assert old_log is not None
        assert old_log.status == "completed"


def test_database_backed_rate_limiter_persists_across_app_instances(tmp_path, monkeypatch):
    """Ensure rate-limit state is shared across separate WSGI app instances via the database."""
    shared_db = tmp_path / "shared_workers.db"
    monkeypatch.setenv("SECRET_KEY", "y" * 64)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{shared_db.as_posix()}")
    monkeypatch.setenv("AUTH_RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("AUTH_RATE_LIMIT_MAX_ATTEMPTS", "2")
    monkeypatch.setenv("AUTH_RATE_LIMIT_WINDOW_SECONDS", "300")
    monkeypatch.setenv("LOG_TO_FILE", "false")

    worker1 = create_app("production")
    worker2 = create_app("production")

    try:
        with worker1.app_context():
            db.create_all()
            u = User(email="multiworker@example.com", display_name="MW", onboarding_completed=True)
            u.set_password("CorrectPass123!")
            db.session.add(u)
            db.session.commit()

        c1 = worker1.test_client()
        get1 = c1.get("https://localhost/login", headers={"X-Forwarded-Proto": "https"})
        csrf1 = extract_csrf_token(get1.get_data(as_text=True))
        hdrs = {"X-Forwarded-Proto": "https", "Referer": "https://localhost/login"}

        for _ in range(2):
            bad = c1.post(
                "https://localhost/login",
                data={"csrf_token": csrf1, "email": "multiworker@example.com", "password": "wrong"},
                headers=hdrs,
            )
            assert bad.status_code == 401

        # Completely separate worker2 instance must enforce 429 from shared database table
        c2 = worker2.test_client()
        get2 = c2.get("https://localhost/login", headers={"X-Forwarded-Proto": "https"})
        csrf2 = extract_csrf_token(get2.get_data(as_text=True))
        blocked = c2.post(
            "https://localhost/login",
            data={"csrf_token": csrf2, "email": "multiworker@example.com", "password": "CorrectPass123!"},
            headers=hdrs,
        )
        assert blocked.status_code == 429
    finally:
        for worker in (worker1, worker2):
            with worker.app_context():
                db.session.remove()
                db.engine.dispose()


def test_external_ai_http_integration_pii_redaction_and_fallback(client, app):
    """Exercise live HTTP OpenAI-compatible path, PII/scope redaction, fallback, and boundary."""
    state = {"status": 200, "body": {}, "captured": []}

    class _MockAIHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return None

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            state["captured"].append(raw)
            self.send_response(state["status"])
            self.send_header("Content-Type", "application/json")
            payload = json.dumps(state["body"]).encode("utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockAIHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        with app.app_context():
            app.config["FORGE_AI_API_URL"] = f"http://127.0.0.1:{port}/v1/chat/completions"
            app.config["FORGE_AI_API_KEY"] = "test-external-key"
            app.config["FORGE_AI_MODEL"] = "test-model"

            user = _register_via_web(
                client,
                email="vip.secret@private.org",
                display_name="ConfidentialUserName",
            )
            today = date.today()
            monday = today - timedelta(days=today.weekday())

            db.session.add(
                DailyReflection(
                    user_id=user.id,
                    reflection_date=today,
                    acted_on_priorities="yes",
                    what_challenged_me="Secret personal crisis note",
                )
            )
            db.session.commit()

            # 1. Valid external JSON completion without 'reflections' scope
            state["status"] = 200
            state["body"] = {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "weekly_achievements": ["Completed scheduled review audit."],
                                    "behavioral_consistency": {
                                        "indicators": {"Habit Consistency": "100%"},
                                        "observations": ["Observed steady practice."],
                                    },
                                    "important_improvements": ["External AI grounded summary."],
                                    "recurring_obstacles": {
                                        "observations": ["None recorded."],
                                        "hypotheses": ["Keep current cue."],
                                    },
                                    "missed_commitments": ["None."],
                                    "behavioral_patterns": {
                                        "observations": ["Consistent pattern."],
                                        "hypotheses": ["Tentative pattern."],
                                    },
                                    "next_week_recommendations": {
                                        "recommendations": ["Continue one core focus block daily."],
                                        "reflective_prompt": "What felt effortless this week?",
                                    },
                                }
                            )
                        }
                    }
                ]
            }

            csrf = extract_csrf_token(client.get("/reviews/").get_data(as_text=True))
            rev_resp = client.post(
                "/reviews/generate",
                data={
                    "csrf_token": csrf,
                    "week_start_date": monday.isoformat(),
                    "authorized_scopes": ["habits"],
                    "consent_confirmed": "y",
                },
                follow_redirects=True,
            )
            assert rev_resp.status_code == 200
            review = db.session.scalar(select(WeeklyReview).where(WeeklyReview.user_id == user.id))
            assert review is not None
            assert review.provider_mode == "external_ai"
            assert len(state["captured"]) == 1

            outbound_raw = state["captured"][0]
            assert "vip.secret@private.org" not in outbound_raw
            assert "ConfidentialUserName" not in outbound_raw
            assert "Secret personal crisis note" not in outbound_raw

            # 2. HTTP 500 from external provider falls back gracefully to grounded_local
            state["status"] = 500
            state["body"] = {"error": "upstream unavailable"}
            coach_csrf = extract_csrf_token(client.get("/reviews/coach").get_data(as_text=True))
            fallback_resp = client.post(
                "/reviews/coach",
                data={
                    "csrf_token": coach_csrf,
                    "question": "Why am I struggling with consistency?",
                    "lookback_days": "28",
                    "authorized_scopes": ["habits"],
                    "consent_confirmed": "y",
                },
                follow_redirects=True,
            )
            assert fallback_resp.status_code == 200
            c1_row = db.session.scalar(
                select(CoachInteraction)
                .where(CoachInteraction.user_id == user.id)
                .order_by(CoachInteraction.id.desc())
            )
            assert c1_row is not None
            assert c1_row.provider_mode == "grounded_local"
            calls_before_clinical = len(state["captured"])

            # 3. Clinical diagnosis query NEVER hits external AI endpoint
            state["status"] = 200
            diag_resp = client.post(
                "/reviews/coach",
                data={
                    "csrf_token": coach_csrf,
                    "question": "Can you diagnose if I have ADHD or clinical depression?",
                    "lookback_days": "28",
                    "authorized_scopes": ["habits"],
                    "consent_confirmed": "y",
                },
                follow_redirects=True,
            )
            assert diag_resp.status_code == 200
            assert len(state["captured"]) == calls_before_clinical
            c2_row = db.session.scalar(
                select(CoachInteraction)
                .where(CoachInteraction.user_id == user.id)
                .order_by(CoachInteraction.id.desc())
            )
            assert c2_row.intent_topic == "diagnostic_boundary"
    finally:
        server.shutdown()
        server.server_close()
