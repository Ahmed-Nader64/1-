"""Tests for Phase 8: Live Focus Timer System and Lightweight Knowledge Management."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app.extensions import db
from app.models.focus_session import FocusSession
from app.models.goal import Goal
from app.models.habit import HabitLog
from app.models.knowledge import LearningRecord
from app.models.task import DailyTask
from app.models.user import User
from app.services.analytics_service import build_analytics_overview
from app.services.habit_service import create_habit
from app.services.identity_service import create_identity
from tests.conftest import extract_csrf_token


def _register_and_login(
    client,
    *,
    email: str,
    display_name: str = "Learner User",
    timezone_name: str = "UTC",
) -> User:
    user = User(
        email=email,
        display_name=display_name,
        timezone=timezone_name,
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
    page = client.get("/focus")
    csrf = extract_csrf_token(page.get_data(as_text=True))
    client.post("/logout", data={"csrf_token": csrf})


def test_focus_and_knowledge_auth_guards(client):
    for path in ("/focus", "/knowledge/", "/knowledge/new"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    # Unauthenticated GET to JSON API returns 401
    get_resp = client.get("/api/v1/focus/active")
    assert get_resp.status_code == 401
    assert get_resp.get_json()["error"] == "unauthorized"

    # Unauthenticated POST without CSRF is blocked by CSRFProtect with 400
    no_csrf_resp = client.post("/api/v1/focus/start", json={"session_type": "pomodoro"})
    assert no_csrf_resp.status_code == 400

    # Unauthenticated POST with a CSRF token returns JSON 401
    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    for api_path in (
        "/api/v1/focus/start",
        "/api/v1/focus/1/interrupt",
        "/api/v1/focus/1/finish",
    ):
        resp = client.post(api_path, headers={"X-CSRFToken": csrf}, json={})
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "unauthorized"


def test_live_focus_timer_lifecycle_interruptions_and_break_exclusion(client, app):
    with app.app_context():
        user = _register_and_login(client, email="focus-live@example.com")
        identity = create_identity(
            user.id,
            name="I am a software developer",
            category="learning",
            why_it_matters="Build reliable systems",
        )
        goal = Goal(
            user_id=user.id,
            identity_id=identity.id,
            title="Learn full-stack development",
            status="active",
        )
        db.session.add(goal)
        db.session.commit()

        habit = create_habit(
            user.id,
            title="Study programming",
            habit_type="duration",
            target_value=45,
            target_unit="minutes",
            minimum_version="Read docs for 5 minutes",
            identity_id=identity.id,
        )
        task = DailyTask(
            user_id=user.id,
            identity_id=identity.id,
            goal_id=goal.id,
            title="Implement Flask login flow",
            scheduled_date=date.today(),
            original_scheduled_date=date.today(),
            priority="high",
            status="pending",
        )
        db.session.add(task)
        db.session.commit()

        # 1. Start a live custom focus session linked to task, habit, goal, identity
        page = client.get("/focus")
        assert page.status_code == 200
        csrf = extract_csrf_token(page.get_data(as_text=True))

        start_resp = client.post(
            "/api/v1/focus/start",
            headers={"X-CSRFToken": csrf},
            json={
                "session_type": "custom",
                "planned_minutes": 45,
                "intention_note": "Flask authentication",
                "identity_id": identity.id,
                "goal_id": goal.id,
                "habit_id": habit.id,
                "task_id": task.id,
            },
        )
        assert start_resp.status_code == 201
        started = start_resp.get_json()["session"]
        assert started["status"] == "in_progress"
        assert started["session_type"] == "custom"
        assert started["task_id"] == task.id
        session_id = started["id"]

        # 2. Starting a second concurrent session returns 409 Conflict with active session payload
        conflict_resp = client.post(
            "/api/v1/focus/start",
            headers={"X-CSRFToken": csrf},
            json={"session_type": "pomodoro", "planned_minutes": 25},
        )
        assert conflict_resp.status_code == 409
        assert conflict_resp.get_json()["error"] == "conflict"
        assert conflict_resp.get_json()["active"]["id"] == session_id

        # 3. Refreshing /focus and hitting /api/v1/focus/active restores the running session
        active_resp = client.get("/api/v1/focus/active")
        assert active_resp.status_code == 200
        assert active_resp.get_json()["active"]["id"] == session_id
        reloaded_html = client.get("/focus").get_data(as_text=True)
        assert "Flask authentication" in reloaded_html

        # 4. Log two interruptions mid-session
        int_1 = client.post(
            f"/api/v1/focus/{session_id}/interrupt",
            headers={"X-CSRFToken": csrf},
            json={"note": "Checked phone message"},
        )
        assert int_1.status_code == 200
        assert int_1.get_json()["session"]["interruption_count"] == 1

        int_2 = client.post(
            f"/api/v1/focus/{session_id}/interrupt",
            headers={"X-CSRFToken": csrf},
            json={"note": ""},
        )
        assert int_2.status_code == 200
        sess_data = int_2.get_json()["session"]
        assert sess_data["interruption_count"] == 2
        assert len(sess_data["interruption_list"]) == 2
        assert sess_data["interruption_list"][0]["note"] == "Checked phone message"
        assert sess_data["interruption_list"][1]["note"] == "Brief distraction"

        # 5. Finish focus session and mark linked task + habit completed
        finish_resp = client.post(
            f"/api/v1/focus/{session_id}/finish",
            headers={"X-CSRFToken": csrf},
            json={
                "status": "completed",
                "actual_minutes": 45,
                "outcome_note": "Completed session cookie hardening",
                "mark_task_done": True,
                "mark_habit_done": True,
            },
        )
        assert finish_resp.status_code == 200
        finished = finish_resp.get_json()["session"]
        assert finished["status"] == "completed"
        assert finished["actual_minutes"] == 45

        db.session.expire_all()
        refreshed_task = db.session.get(DailyTask, task.id)
        assert refreshed_task.status == "completed"
        habit_log = db.session.scalar(
            select(HabitLog).where(HabitLog.habit_id == habit.id)
        )
        assert habit_log is not None
        assert habit_log.status == "completed"
        assert habit_log.achieved_value == 45.0

        # 6. Start & complete a short_break and verify analytics excludes break minutes from work focus
        brk_start = client.post(
            "/api/v1/focus/start",
            headers={"X-CSRFToken": csrf},
            json={"session_type": "short_break", "planned_minutes": 5},
        )
        assert brk_start.status_code == 201
        brk_id = brk_start.get_json()["session"]["id"]

        brk_finish = client.post(
            f"/api/v1/focus/{brk_id}/finish",
            headers={"X-CSRFToken": csrf},
            json={"status": "completed", "actual_minutes": 5},
        )
        assert brk_finish.status_code == 200
        assert brk_finish.get_json()["summary"]["work_minutes_today"] == 45
        assert brk_finish.get_json()["summary"]["break_sessions_today"] == 1

        overview = build_analytics_overview(user, range_key="7d")
        assert overview["indicators"]["focus_time"]["total_minutes"] == 45
        assert overview["indicators"]["focus_time"]["sessions_count"] == 1


def test_knowledge_management_flow_filters_and_isolation(client, app):
    with app.app_context():
        owner = _register_and_login(client, email="know-owner@example.com")
        identity = create_identity(
            owner.id,
            name="I am a software developer",
            category="learning",
            why_it_matters="Ship thoughtful software",
        )
        goal = Goal(
            user_id=owner.id,
            identity_id=identity.id,
            title="Learn full-stack development",
            status="active",
        )
        db.session.add(goal)
        db.session.commit()

        habit = create_habit(
            owner.id,
            title="Study programming",
            habit_type="completion",
            minimum_version="10m reading",
            identity_id=identity.id,
        )
        focus_sess = FocusSession(
            user_id=owner.id,
            identity_id=identity.id,
            goal_id=goal.id,
            habit_id=habit.id,
            session_type="custom",
            session_date=date.today(),
            intention_note="Flask authentication",
            planned_minutes=45,
            actual_minutes=45,
            started_at=db.session.get(User, owner.id).created_at,
            ended_at=db.session.get(User, owner.id).created_at,
            status="completed",
            outcome_note="Reviewed Flask-Login session cookies",
        )
        db.session.add(focus_sess)
        db.session.commit()

        # 1. GET /knowledge/new?focus_session_id=... prefills connected behavioral chain
        prefill_resp = client.get(f"/knowledge/new?focus_session_id={focus_sess.id}")
        assert prefill_resp.status_code == 200
        prefill_html = prefill_resp.get_data(as_text=True)
        assert "Flask authentication" in prefill_html
        csrf = extract_csrf_token(prefill_html)

        create_resp = client.post(
            "/knowledge/new",
            data={
                "csrf_token": csrf,
                "subject": "Backend engineering",
                "topic": "Flask authentication",
                "completion_date": date.today().isoformat(),
                "learning_source": "Flask-Login & OWASP session cheatsheet",
                "related_skills": "Backend development, Security, backend development",
                "key_takeaways": "Regenerate session identifiers on login\nUse HttpOnly and SameSite=Lax cookies",
                "practical_applications": "Verify FORGE auth cookie settings in production config.",
                "questions": "When should remember-me duration be shortened?",
                "notes": "Focus session helped solidify login_required vs custom 401 API handlers.",
                "identity_id": str(identity.id),
                "goal_id": str(goal.id),
                "habit_id": str(habit.id),
                "focus_session_id": str(focus_sess.id),
            },
            follow_redirects=True,
        )
        assert create_resp.status_code == 200
        detail_html = create_resp.get_data(as_text=True)
        assert "Flask authentication" in detail_html
        assert "I am a software developer" in detail_html
        assert "Learn full-stack development" in detail_html
        assert "Study programming" in detail_html
        assert "45m" in detail_html

        rec = db.session.scalar(
            select(LearningRecord).where(LearningRecord.user_id == owner.id)
        )
        assert rec is not None
        assert rec.skill_list == ["Backend development", "Security"]
        assert len(rec.takeaway_list) == 2
        assert len(rec.question_list) == 1

        # 2. Filters on /knowledge/
        by_skill = client.get("/knowledge/?skill=Security")
        assert by_skill.status_code == 200
        assert b"Flask authentication" in by_skill.data
        assert b"45m" in by_skill.data

        by_miss = client.get("/knowledge/?subject=Unrelated")
        assert by_miss.status_code == 200
        assert b"Flask authentication" not in by_miss.data

        # 3. Edit learning record
        edit_page = client.get(f"/knowledge/{rec.id}/edit")
        assert edit_page.status_code == 200
        edit_csrf = extract_csrf_token(edit_page.get_data(as_text=True))
        edit_resp = client.post(
            f"/knowledge/{rec.id}/edit",
            data={
                "csrf_token": edit_csrf,
                "subject": "Backend engineering",
                "topic": "Flask authentication & CSRF protection",
                "completion_date": (date.today() - timedelta(days=1)).isoformat(),
                "learning_source": "Flask-WTF docs",
                "related_skills": "Backend development, Flask",
                "key_takeaways": "Protect every state-changing POST with CSRF tokens",
                "practical_applications": "Audit API calls to use forgeFetch.",
                "questions": "",
                "notes": "",
                "identity_id": str(identity.id),
                "goal_id": str(goal.id),
                "habit_id": str(habit.id),
                "focus_session_id": str(focus_sess.id),
            },
            follow_redirects=True,
        )
        assert edit_resp.status_code == 200
        assert b"CSRF protection" in edit_resp.data

        # 4. Cross-user isolation: another user gets 404 on owner's focus session & knowledge record
        _logout(client)
        _register_and_login(client, email="know-other@example.com")

        assert client.get(f"/knowledge/{rec.id}").status_code == 404
        assert client.get(f"/knowledge/{rec.id}/edit").status_code == 404
        assert client.get(f"/knowledge/new?focus_session_id={focus_sess.id}").status_code == 404

        other_page = client.get("/focus")
        other_csrf = extract_csrf_token(other_page.get_data(as_text=True))

        assert (
            client.post(
                f"/knowledge/{rec.id}/delete",
                data={"csrf_token": other_csrf},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/v1/focus/{focus_sess.id}/interrupt",
                headers={"X-CSRFToken": other_csrf},
                json={"note": "Intrusion"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/v1/focus/start",
                headers={"X-CSRFToken": other_csrf},
                json={"task_id": 999999, "session_type": "pomodoro"},
            ).status_code
            == 404
        )

        # 5. Log back in as owner and delete record
        _logout(client)
        login_page = client.get("/login")
        login_csrf = extract_csrf_token(login_page.get_data(as_text=True))
        client.post(
            "/login",
            data={
                "csrf_token": login_csrf,
                "email": "know-owner@example.com",
                "password": "StrongPassword123!",
            },
        )
        del_page = client.get(f"/knowledge/{rec.id}")
        del_csrf = extract_csrf_token(del_page.get_data(as_text=True))
        del_resp = client.post(
            f"/knowledge/{rec.id}/delete",
            data={"csrf_token": del_csrf},
            follow_redirects=True,
        )
        assert del_resp.status_code == 200
        assert db.session.get(LearningRecord, rec.id) is None
