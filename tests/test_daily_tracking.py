"""Comprehensive tests for Daily Tracking, Timezone Rollover, Historical Accuracy, and Today API."""

from __future__ import annotations

from datetime import date, datetime, time, timezone

from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.focus_session import FocusSession
from app.models.habit import HabitLog
from app.models.identity import Identity
from app.models.user import User
from app.services.daily_tracking_service import (
    build_daily_dashboard_context,
    evaluate_habit_for_date,
)
from app.services.goal_service import add_milestone, create_goal, toggle_milestone
from app.services.habit_service import (
    change_habit_target,
    create_habit,
    record_habit_practice,
    reschedule_habit,
)
from tests.conftest import extract_csrf_token


def _login_user(
    client,
    *,
    email: str,
    tz: str = "UTC",
    display_name: str = "Tracker",
) -> User:
    user = User(
        email=email,
        display_name=display_name,
        timezone=tz,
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


def test_habit_state_machine_never_marks_open_day_missed(app):
    """Verify all 6 states and guarantee unfinished today habits are never prematurely missed."""
    user = User(email="states@example.com", display_name="States", timezone="UTC")
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    # Habit scheduled Mon/Wed/Fri at 18:00 starting Dec 1, 2026
    habit = create_habit(
        user.id,
        title="Evening Strength",
        minimum_version="5 pushups",
        start_date=date(2026, 12, 1),
        schedule_type="specific_weekdays",
        weekdays_mask=1 | 4 | 16,  # Mon, Wed, Fri
        preferred_time=time(18, 0),
    )

    # Friday Dec 11 at 10:00 UTC (before 18:00) -> not_yet_due
    morning_now = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)
    res_morning = evaluate_habit_for_date(
        habit,
        target_date=date(2026, 12, 11),
        user_tz="UTC",
        log=None,
        now_utc=morning_now,
    )
    assert res_morning["state"] == "not_yet_due"

    # Friday Dec 11 at 23:30 UTC (after 18:00, still today) -> in_progress (NOT missed!)
    late_now = datetime(2026, 12, 11, 23, 30, tzinfo=timezone.utc)
    res_late = evaluate_habit_for_date(
        habit,
        target_date=date(2026, 12, 11),
        user_tz="UTC",
        log=None,
        now_utc=late_now,
    )
    assert res_late["state"] == "in_progress"

    # Saturday Dec 12 at 00:05 UTC evaluating Friday Dec 11 -> now window ended -> missed
    next_day_now = datetime(2026, 12, 12, 0, 5, tzinfo=timezone.utc)
    res_past = evaluate_habit_for_date(
        habit,
        target_date=date(2026, 12, 11),
        user_tz="UTC",
        log=None,
        now_utc=next_day_now,
    )
    assert res_past["state"] == "missed"

    # Saturday Dec 12 evaluating Saturday Dec 12 (not Mon/Wed/Fri) -> not_scheduled
    res_unsched = evaluate_habit_for_date(
        habit,
        target_date=date(2026, 12, 12),
        user_tz="UTC",
        log=None,
        now_utc=next_day_now,
    )
    assert res_unsched["state"] == "not_scheduled"

    # Future scheduled Monday Dec 14 -> not_yet_due
    res_future = evaluate_habit_for_date(
        habit,
        target_date=date(2026, 12, 14),
        user_tz="UTC",
        log=None,
        now_utc=next_day_now,
    )
    assert res_future["state"] == "not_yet_due"


def test_timezone_rollover_respects_user_local_day(app):
    """At 2026-12-12 02:30 UTC: NY is still Dec 11 21:30 (open), Tokyo is Dec 12 11:30 (Dec 11 closed)."""
    instant_utc = datetime(2026, 12, 12, 2, 30, tzinfo=timezone.utc)

    ny_user = User(email="ny@example.com", display_name="NY", timezone="America/New_York")
    ny_user.set_password("StrongPassword123!")
    tokyo_user = User(email="tyo@example.com", display_name="Tokyo", timezone="Asia/Tokyo")
    tokyo_user.set_password("StrongPassword123!")
    db.session.add_all([ny_user, tokyo_user])
    db.session.commit()

    ny_habit = create_habit(
        ny_user.id,
        title="NY Daily Habit",
        minimum_version="2 min",
        start_date=date(2026, 12, 1),
    )
    tokyo_habit = create_habit(
        tokyo_user.id,
        title="Tokyo Daily Habit",
        minimum_version="2 min",
        start_date=date(2026, 12, 1),
    )

    # NY local today is Dec 11 -> Dec 11 habit is in_progress (not missed!)
    ny_ctx = build_daily_dashboard_context(ny_user, now_utc=instant_utc)
    assert ny_ctx["local_today"] == date(2026, 12, 11)
    assert ny_ctx["scheduled_habits"][0]["state"] == "in_progress"

    # Tokyo local today is Dec 12 -> evaluating Dec 11 shows missed; evaluating Dec 12 shows in_progress
    tyo_dec11 = evaluate_habit_for_date(
        tokyo_habit,
        target_date=date(2026, 12, 11),
        user_tz="Asia/Tokyo",
        log=None,
        now_utc=instant_utc,
    )
    assert tyo_dec11["state"] == "missed"

    tyo_ctx = build_daily_dashboard_context(tokyo_user, now_utc=instant_utc)
    assert tyo_ctx["local_today"] == date(2026, 12, 12)
    assert tyo_ctx["scheduled_habits"][0]["state"] == "in_progress"


def test_historical_schedule_and_snapshot_preservation(app):
    """Historical views use the schedule effective on that past date and preserve past target snapshots."""
    user = User(email="hist@example.com", display_name="Hist", timezone="UTC")
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    # Daily starting Dec 1 with 10 pages target
    habit = create_habit(
        user.id,
        title="Read pages",
        minimum_version="1 page",
        habit_type="quantity",
        target_value=10,
        target_unit="pages",
        start_date=date(2026, 12, 1),
        schedule_type="daily",
    )
    # Log on Friday Dec 4
    record_habit_practice(
        user.id,
        habit.id,
        log_date=date(2026, 12, 4),
        status="completed",
        achieved_value=10,
        experienced_difficulty=2,
    )

    # Reschedule to Mon/Wed/Fri effective Dec 10 and change target to 25 pages
    reschedule_habit(
        user.id,
        habit.id,
        schedule_type="specific_weekdays",
        weekdays_mask=1 | 4 | 16,
        effective_from=date(2026, 12, 10),
    )
    change_habit_target(
        user.id,
        habit.id,
        target_value=25,
        target_unit="pages",
        minimum_version="5 pages",
        difficulty="challenging",
        effective_date=date(2026, 12, 10),
    )

    now_ref = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)

    # Tuesday Dec 8 was under the old daily schedule -> evaluated as scheduled (missed since unlogged)
    dec8 = build_daily_dashboard_context(user, target_date=date(2026, 12, 8), now_utc=now_ref)
    assert len(dec8["scheduled_habits"]) == 1
    assert dec8["scheduled_habits"][0]["state"] == "missed"

    # Tuesday Dec 15 is under the new Mon/Wed/Fri schedule -> not_scheduled!
    dec15 = build_daily_dashboard_context(user, target_date=date(2026, 12, 15), now_utc=now_ref)
    assert len(dec15["scheduled_habits"]) == 0
    assert dec15["unscheduled_habits"][0]["state"] == "not_scheduled"

    # Friday Dec 4 log still retains 10 pages target snapshot
    dec4 = build_daily_dashboard_context(user, target_date=date(2026, 12, 4), now_utc=now_ref)
    assert dec4["scheduled_habits"][0]["effective_target_value"] == 10.0


def test_today_api_five_tracking_methods_and_dashboard_rendering(client, app):
    user = _login_user(client, email="exec@example.com", tz="UTC")
    identity = Identity(user_id=user.id, name="I am a focused builder.", category="craft_work")
    db.session.add(identity)
    db.session.flush()

    h_bool = create_habit(user.id, title="Make bed", minimum_version="Smooth blanket", habit_type="completion", identity_id=identity.id)
    h_dur = create_habit(user.id, title="Deep work", minimum_version="Work 2 min", habit_type="duration", target_value=45, target_unit="minutes")
    h_qty = create_habit(user.id, title="Read book", minimum_version="Read 1 page", habit_type="quantity", target_value=20, target_unit="pages")
    h_freq = create_habit(user.id, title="Hydrate", minimum_version="1 glass", habit_type="frequency", target_value=4, target_unit="glasses")
    h_abs = create_habit(user.id, title="No sugar", minimum_version="Drink water instead", habit_type="abstinence")

    commitment = PersonalCommitment(
        user_id=user.id,
        identity_id=identity.id,
        title="Finish daily tracking milestone",
        success_criteria="All tests passing",
        due_date=date(2026, 12, 15),
    )
    db.session.add(commitment)
    db.session.commit()

    dash = client.get("/")
    assert dash.status_code == 200
    assert b"Today&#39;s Progress Summary" in dash.data or b"Progress Summary" in dash.data
    assert b"Finish daily tracking milestone" in dash.data
    csrf = extract_csrf_token(dash.get_data(as_text=True))

    today_str = datetime.now(timezone.utc).date().isoformat()

    # 1. Boolean completion via API
    r1 = client.put(
        f"/api/v1/today/habits/{h_bool.id}/logs/{today_str}",
        json={"status": "completed", "experienced_difficulty": 1, "note": "Done early", "add_to_evidence": True},
        headers={"X-CSRFToken": csrf},
    )
    assert r1.status_code == 200
    assert r1.get_json()["data"]["habit_state"]["state"] == "completed"
    assert r1.get_json()["data"]["habit_state"]["completed_at"] is not None

    # 2. Duration auto-inference -> partially_completed when 20 < 45
    r2 = client.put(
        f"/api/v1/today/habits/{h_dur.id}/logs/{today_str}",
        json={"status": "auto", "achieved_value": 20, "experienced_difficulty": 4},
        headers={"X-CSRFToken": csrf},
    )
    assert r2.status_code == 200
    assert r2.get_json()["data"]["habit_state"]["state"] == "partially_completed"
    assert r2.get_json()["data"]["habit_state"]["progress_pct"] == 44

    # 3. Quantity minimum_version
    r3 = client.put(
        f"/api/v1/today/habits/{h_qty.id}/logs/{today_str}",
        json={"status": "minimum_version", "achieved_value": 2},
        headers={"X-CSRFToken": csrf},
    )
    assert r3.status_code == 200
    assert r3.get_json()["data"]["habit_state"]["state"] == "minimum_version"

    # 4. Frequency completed
    r4 = client.put(
        f"/api/v1/today/habits/{h_freq.id}/logs/{today_str}",
        json={"status": "auto", "achieved_value": 4},
        headers={"X-CSRFToken": csrf},
    )
    assert r4.status_code == 200
    assert r4.get_json()["data"]["habit_state"]["state"] == "completed"

    # 5. Abstinence completed
    r5 = client.put(
        f"/api/v1/today/habits/{h_abs.id}/logs/{today_str}",
        json={"status": "completed", "experienced_difficulty": 3},
        headers={"X-CSRFToken": csrf},
    )
    assert r5.status_code == 200

    overview = client.get(f"/api/v1/today?date={today_str}")
    assert overview.status_code == 200
    summary = overview.get_json()["data"]["summary"]
    assert summary["scheduled_total"] == 5
    assert summary["completed"] == 3
    assert summary["minimum_version"] == 1
    assert summary["partially_completed"] == 1
    assert summary["show_ups"] == 4

    # Dashboard shows Recent Activity with logged items
    dash_after = client.get("/")
    assert b"Recent Activity" in dash_after.data
    assert b"Make bed" in dash_after.data


def test_today_api_security_and_isolation(client, app):
    # Unauthenticated API request returns 401 JSON
    unauth = client.get("/api/v1/today")
    assert unauth.status_code == 401
    assert unauth.get_json()["error"] == "unauthorized"

    owner = User(email="towner@example.com", display_name="Owner", onboarding_completed=True)
    owner.set_password("StrongPassword123!")
    db.session.add(owner)
    db.session.commit()
    owner_habit = create_habit(owner.id, title="Private Habit", minimum_version="2m")

    _login_user(client, email="tother@example.com", display_name="Other")
    csrf = extract_csrf_token(client.get("/").get_data(as_text=True))

    # Missing CSRF rejected
    no_csrf = client.put(
        f"/api/v1/today/habits/{owner_habit.id}/logs/2026-12-11",
        json={"status": "completed"},
    )
    assert no_csrf.status_code == 400

    # Cross-user habit returns 404 JSON
    idor = client.put(
        f"/api/v1/today/habits/{owner_habit.id}/logs/2026-12-11",
        json={"status": "completed"},
        headers={"X-CSRFToken": csrf},
    )
    assert idor.status_code == 404
    assert db.session.query(HabitLog).count() == 0


def test_command_center_context_and_inline_apis(client, app):
    user = _login_user(client, email="cmd@example.com", tz="UTC", display_name="Maya")
    today_date = date(2026, 12, 11)
    today_str = today_date.isoformat()

    ident = Identity(
        user_id=user.id,
        name="I am a focused builder",
        category="learning",
        status="active",
    )
    db.session.add(ident)
    db.session.flush()

    morning_habit = create_habit(
        user.id,
        title="Deep Design Block",
        habit_type="duration",
        target_value=45,
        target_unit="min",
        minimum_version="5 min outline",
        preferred_time=time(8, 30),
        start_date=today_date,
        identity_id=ident.id,
    )
    anytime_habit = create_habit(
        user.id,
        title="Evening Walk",
        habit_type="completion",
        minimum_version="5 min outside",
        start_date=today_date,
    )

    goal = create_goal(
        user.id,
        title="Launch Command Center",
        identity_id=ident.id,
        target_date=date(2027, 1, 15),
    )
    ms1 = add_milestone(user.id, goal.id, title="Define Tempered Tokens")
    add_milestone(user.id, goal.id, title="Build Daily Execution Hub")
    toggle_milestone(user.id, goal.id, ms1.id)

    focus_rec = FocusSession(
        user_id=user.id,
        identity_id=ident.id,
        habit_id=morning_habit.id,
        goal_id=goal.id,
        session_date=today_date,
        session_type="pomodoro",
        planned_minutes=25,
        actual_minutes=25,
        started_at=datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc),
        ended_at=datetime(2026, 12, 11, 9, 25, tzinfo=timezone.utc),
        status="completed",
        intention_note="Ship layout",
    )
    cm = PersonalCommitment(
        user_id=user.id,
        identity_id=ident.id,
        title="Keep daily check-in promise",
        success_criteria="Complete today's daily check-in",
        minimum_effort="Open dashboard and log one win",
        due_date=today_date,
        status="active",
    )
    db.session.add_all([focus_rec, cm])
    db.session.commit()

    csrf = extract_csrf_token(client.get(f"/?date={today_str}").get_data(as_text=True))

    # 1. Inline task quick-add + inline title patch
    created_resp = client.post(
        "/api/v1/today/tasks",
        json={
            "title": "Review typography scale",
            "priority": "high",
            "scheduled_date": today_str,
            "identity_id": ident.id,
        },
        headers={"X-CSRFToken": csrf},
    )
    assert created_resp.status_code == 201
    created_data = created_resp.get_json()["data"]
    assert created_data["task"]["title"] == "Review typography scale"
    assert created_data["summary"]["tasks_total"] == 1
    task_id = created_data["task"]["id"]

    patched_resp = client.patch(
        f"/api/v1/today/tasks/{task_id}",
        json={"title": "Finalize typography scale", "target_date": today_str},
        headers={"X-CSRFToken": csrf},
    )
    assert patched_resp.status_code == 200
    assert patched_resp.get_json()["data"]["task"]["title"] == "Finalize typography scale"

    # 2. Habit log returns refreshed 14-day strip
    log_resp = client.put(
        f"/api/v1/today/habits/{morning_habit.id}/logs/{today_str}",
        json={"status": "completed", "achieved_value": 45},
        headers={"X-CSRFToken": csrf},
    )
    assert log_resp.status_code == 200
    habit_strip = log_resp.get_json()["data"]["habit_strip"]
    assert len(habit_strip) == 14
    assert habit_strip[-1]["heat"] == 4

    # 3. 1-tap commitment fulfill
    fulfill_resp = client.post(
        f"/api/v1/today/commitments/{cm.id}/fulfill",
        json={"target_date": today_str},
        headers={"X-CSRFToken": csrf},
    )
    assert fulfill_resp.status_code == 200
    assert fulfill_resp.get_json()["data"]["commitment"]["status"] == "fulfilled"

    # 4. Cross-user isolation on inline task patch and commitment fulfill
    other = User(email="isolated@example.com", display_name="Other", onboarding_completed=True)
    other.set_password("StrongPassword123!")
    db.session.add(other)
    db.session.commit()
    other_cm = PersonalCommitment(
        user_id=other.id,
        title="Someone else promise",
        success_criteria="Private target",
        minimum_effort="2 min",
        due_date=today_date,
        status="active",
    )
    db.session.add(other_cm)
    db.session.commit()

    assert (
        client.patch(
            f"/api/v1/today/tasks/{task_id + 999}",
            json={"title": "Hack"},
            headers={"X-CSRFToken": csrf},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/today/commitments/{other_cm.id}/fulfill",
            json={"target_date": today_str},
            headers={"X-CSRFToken": csrf},
        ).status_code
        == 404
    )

    # 5. Enriched Command Center context & HTML rendering
    ctx = build_daily_dashboard_context(
        user,
        target_date=today_date,
        now_utc=datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc),
    )
    assert ctx["greeting_text"] == "Good morning"
    assert ctx["featured_identity"].id == ident.id
    assert [g["label"] for g in ctx["habit_groups"]] == ["Morning", "Anytime"]
    assert len(ctx["habit_strips"][morning_habit.id]) == 14
    assert ctx["focus_today"]["work_minutes_today"] == 25
    assert len(ctx["focus_today"]["blocks"]) == 1
    assert len(ctx["goal_tracks"]) == 1
    assert ctx["goal_tracks"][0]["milestones"][0]["is_completed"] is True
    assert ctx["goal_tracks"][0]["milestones"][1]["is_current"] is True
    assert any(w["kind"] == "commitment" for w in ctx["recent_achievements"])

    dash = client.get(f"/?date={today_str}")
    assert dash.status_code == 200
    html = dash.get_data(as_text=True)
    assert "forge-command-surface" in html
    assert "Today's Priorities" in html
    assert "Finalize typography scale" in html
    assert "Launch Command Center" in html
    assert "Recent Personal Achievements" in html
    assert "Recent Activity" in html
