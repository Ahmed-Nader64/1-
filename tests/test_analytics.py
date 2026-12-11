"""Comprehensive tests for Analytics, Behavioral Pattern Analysis, Chart.js API, FullCalendar, and Focus."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from app.extensions import db
from app.models.goal import Goal, GoalMilestone
from app.models.identity import Identity
from app.models.psychology import DailyReflection
from app.models.task import DailyTask
from app.models.user import User
from app.services.analytics_service import (
    build_analytics_overview,
    build_calendar_events,
    build_day_detail,
)
from app.services.commitment_service import (
    create_commitment,
    fulfill_commitment,
    mark_commitment_missed,
)
from app.services.focus_service import log_focus_session
from app.services.habit_service import (
    create_habit,
    record_habit_practice,
    reschedule_habit,
)
from tests.conftest import extract_csrf_token


def _login_user(client, *, email: str) -> User:
    user = User(email=email, display_name="Analyst", onboarding_completed=True)
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": email, "password": "StrongPassword123!"},
    )
    return user


def test_analytics_auth_and_empty_missing_data_safety(client, app):
    for path in ("/analytics/", "/analytics/calendar", "/focus"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    for api_path in (
        "/api/v1/analytics/overview",
        "/api/v1/analytics/calendar?start=2026-12-01&end=2026-12-31",
        "/api/v1/analytics/day/2026-12-11",
    ):
        resp = client.get(api_path)
        assert resp.status_code == 401
        assert resp.get_json()["error"] == "unauthorized"

    # Brand-new user with zero data gets clean 200 responses with None rates (no ZeroDivisionError)
    _login_user(client, email="empty@example.com")
    assert client.get("/analytics/").status_code == 200
    assert client.get("/analytics/calendar").status_code == 200
    api_res = client.get("/api/v1/analytics/overview?range=30d")
    assert api_res.status_code == 200
    data = api_res.get_json()["data"]
    assert data["indicators"]["habit_consistency"]["rate_pct"] is None
    assert data["indicators"]["task_completion"]["rate_pct"] is None
    assert data["indicators"]["commitment_fulfillment"]["rate_pct"] is None
    assert data["indicators"]["focus_time"]["total_minutes"] == 0


def test_comprehensive_analytics_separate_indicators_comparisons_and_patterns(app):
    """Verify all 8 analytics dimensions, comparisons, historical schedules, and behavioral patterns."""
    user = User(email="rich@example.com", display_name="Rich", timezone="UTC")
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.flush()

    id_learn = Identity(user_id=user.id, name="I am a disciplined learner.", color_hex="#1E40AF")
    id_health = Identity(user_id=user.id, name="I am physically active.", color_hex="#2F855A")
    db.session.add_all([id_learn, id_health])
    db.session.commit()

    # Reference date: Friday Dec 11, 2026
    now_ref = datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc)
    today = date(2026, 12, 11)

    # Consistent habit (started Nov 1, daily): 100% in Dec 1..10
    h_study = create_habit(
        user.id,
        title="Morning Study",
        minimum_version="5 min",
        identity_id=id_learn.id,
        start_date=date(2026, 11, 1),
        schedule_type="daily",
    )
    # Historically rescheduled habit: daily Dec 1..4, then Mon/Wed/Fri Dec 5..11
    h_run = create_habit(
        user.id,
        title="Run Outdoors",
        minimum_version="Walk 5 min",
        identity_id=id_health.id,
        start_date=date(2026, 12, 1),
        schedule_type="daily",
    )
    reschedule_habit(
        user.id,
        h_run.id,
        schedule_type="specific_weekdays",
        weekdays_mask=1 | 4 | 16,  # Mon, Wed, Fri
        effective_from=date(2026, 12, 5),
    )

    # Log Study every day Nov 25 .. Dec 10 (plus 1 minimum_version on Dec 8)
    for offset in range(1, 17):
        d = today - timedelta(days=offset)
        record_habit_practice(
            user.id,
            h_study.id,
            log_date=d,
            status="minimum_version" if d == date(2026, 12, 8) else "completed",
        )

    # Log Run on Dec 1 and Dec 7 (Mon), miss Dec 2/3/4 and Dec 9 (Wed) with obstacle tags
    record_habit_practice(user.id, h_run.id, log_date=date(2026, 12, 1), status="completed")
    record_habit_practice(user.id, h_run.id, log_date=date(2026, 12, 7), status="completed")
    record_habit_practice(
        user.id,
        h_run.id,
        log_date=date(2026, 12, 9),
        status="missed",
        obstacle_tag="schedule_conflict",
    )

    # Tasks: 2 completed, 1 pending -> 67%
    t1 = DailyTask(user_id=user.id, title="T1", scheduled_date=date(2026, 12, 10), original_scheduled_date=date(2026, 12, 10), status="completed")
    t2 = DailyTask(user_id=user.id, title="T2", scheduled_date=date(2026, 12, 9), original_scheduled_date=date(2026, 12, 9), status="completed")
    t3 = DailyTask(user_id=user.id, title="T3", scheduled_date=date(2026, 12, 11), original_scheduled_date=date(2026, 12, 11), status="pending")
    db.session.add_all([t1, t2, t3])

    # Commitments: 1 fulfilled, 1 missed -> 50%
    c1 = create_commitment(user.id, title="Commitment 1", success_criteria="Done", due_date=date(2026, 12, 9), identity_id=id_learn.id)
    fulfill_commitment(user.id, c1.id, fulfillment_date=date(2026, 12, 9))
    c2 = create_commitment(user.id, title="Commitment 2", success_criteria="Done", due_date=date(2026, 12, 10))
    mark_commitment_missed(user.id, c2.id, obstacle_tag="over_scoped")

    # Goal + Milestones (1 of 2 completed -> 50%)
    goal = Goal(user_id=user.id, identity_id=id_learn.id, title="Master Algorithms", status="active")
    db.session.add(goal)
    db.session.flush()
    db.session.add_all([
        GoalMilestone(goal_id=goal.id, title="Graphs", sort_order=1, is_completed=True),
        GoalMilestone(goal_id=goal.id, title="Dynamic Programming", sort_order=2, is_completed=False),
    ])
    db.session.commit()

    # Focus sessions: 45m this week, 30m in Nov (previous month)
    log_focus_session(
        user.id,
        session_date=date(2026, 12, 10),
        planned_minutes=45,
        actual_minutes=45,
        status="completed",
        identity_id=id_learn.id,
        goal_id=goal.id,
    )
    log_focus_session(
        user.id,
        session_date=date(2026, 11, 20),
        planned_minutes=30,
        actual_minutes=30,
        status="completed",
        identity_id=id_learn.id,
    )

    # Reflection on Dec 10 (a successful day)
    db.session.add(DailyReflection(user_id=user.id, reflection_date=date(2026, 12, 10), acted_on_priorities="yes", energy_level=4))
    db.session.commit()

    overview = build_analytics_overview(
        user,
        range_key="14d",
        habit_ids=[h_study.id, h_run.id],
        now_utc=now_ref,
    )

    # 1. Separate indicators (no merged score)
    ind = overview["indicators"]
    assert ind["habit_consistency"]["minimum_version"] == 1
    assert ind["task_completion"]["completed"] == 2
    assert ind["task_completion"]["total"] == 3
    assert ind["task_completion"]["rate_pct"] == 67
    assert ind["commitment_fulfillment"]["rate_pct"] == 50
    assert ind["focus_time"]["total_minutes"] == 45

    # 2. Heatmap has 84 cells
    assert len(overview["heatmap"]["cells"]) == 84

    # 3. Weekly & Monthly comparisons
    assert overview["weekly_comparison"]["current_totals"]["focus_minutes"] == 45
    assert overview["monthly_comparison"]["previous_totals"]["focus_minutes"] == 30
    assert overview["monthly_comparison"]["current_totals"]["focus_minutes"] == 45

    # 4. Multi-habit comparison
    series_by_id = {s["habit_id"]: s for s in overview["habit_trends"]["series"]}
    assert series_by_id[h_study.id]["rate_pct"] == 100
    assert series_by_id[h_run.id]["revisions_count"] >= 1
    # Run was only scheduled on Dec 1..4 (daily) and Dec 7/9 (Mon/Wed); Dec 6/8/10 (Sun/Tue/Thu) were NOT scheduled!
    assert series_by_id[h_run.id]["missed"] == 4  # Dec 2, Dec 3, Dec 4, Dec 9

    # 5. Goal progress & Identity distribution
    assert overview["goal_progress"][0]["progress_pct"] == 50
    assert overview["goal_progress"][0]["focus_minutes"] == 45
    assert "I am a disciplined learner." in overview["identity_distribution"]["labels"]

    # 6. Behavioral pattern analysis
    ba = overview["behavioral_analysis"]
    assert ba["most_consistent_habits"][0]["habit_id"] == h_study.id
    assert ba["frequently_missed_habits"][0]["habit_id"] == h_run.id
    obstacle_tags = {o["tag"] for o in ba["common_failure_reasons"]}
    assert "schedule_conflict" in obstacle_tags
    assert ba["successful_day_patterns"]["successful_days_count"] >= 1


def test_focus_logging_calendar_api_and_cross_user_isolation(client, app):
    owner = _login_user(client, email="calowner@example.com")
    id_owner = Identity(user_id=owner.id, name="Owner Identity")
    db.session.add(id_owner)
    db.session.commit()
    h_owner = create_habit(owner.id, title="Owner Focus Habit", minimum_version="2m", identity_id=id_owner.id)

    # Log focus session via /focus
    focus_page = client.get("/focus")
    assert focus_page.status_code == 200
    csrf = extract_csrf_token(focus_page.get_data(as_text=True))

    post_focus = client.post(
        "/focus",
        data={
            "csrf_token": csrf,
            "session_date": "2026-12-11",
            "planned_minutes": "25",
            "actual_minutes": "25",
            "status": "completed",
            "intention_note": "Finish analytics tests",
            "identity_id": str(id_owner.id),
            "habit_id": str(h_owner.id),
            "goal_id": "0",
        },
        follow_redirects=True,
    )
    assert post_focus.status_code == 200
    assert b"Finish analytics tests" in post_focus.data

    # FullCalendar events & day detail API
    cal_resp = client.get("/api/v1/analytics/calendar?start=2026-12-01T00:00:00Z&end=2026-12-31T00:00:00Z")
    assert cal_resp.status_code == 200
    events = cal_resp.get_json()
    assert any("Focus: 25m" in ev["title"] for ev in events)

    day_resp = client.get("/api/v1/analytics/day/2026-12-11")
    assert day_resp.status_code == 200
    day_data = day_resp.get_json()["data"]
    assert day_data["focus_sessions"][0]["actual_minutes"] == 25

    # Invalid calendar dates return 400
    assert client.get("/api/v1/analytics/calendar?start=bad&end=2026-12-31").status_code == 400
    assert client.get("/api/v1/analytics/day/not-a-date").status_code == 400

    # Cross-user isolation: User B cannot view Owner's habits via habit_ids filter or calendar
    csrf_out = extract_csrf_token(client.get("/focus").get_data(as_text=True))
    client.post("/logout", data={"csrf_token": csrf_out})
    _login_user(client, email="calother@example.com")

    leak_check = client.get(f"/api/v1/analytics/overview?habit_ids={h_owner.id}").get_json()["data"]
    assert leak_check["all_habits"] == []
    assert leak_check["habit_trends"]["series"] == []
    assert leak_check["indicators"]["focus_time"]["total_minutes"] == 0
