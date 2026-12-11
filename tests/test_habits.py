"""Comprehensive tests for the Atomic Habits Habit Management System."""

from __future__ import annotations

from datetime import date

from app.extensions import db
from app.models.habit import Habit, HabitLog, HabitRevision, HabitSchedule, HabitStack
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.user import User
from app.services.habit_service import (
    HabitNotFoundError,
    HabitServiceError,
    add_habit_stack,
    create_habit,
)
from tests.conftest import extract_csrf_token


def _login_user(client, *, email: str, display_name: str = "Builder") -> User:
    user = User(email=email, display_name=display_name, onboarding_completed=True)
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


def test_habit_routes_require_authentication(client):
    for path in ("/habits/", "/habits/new", "/habits/stacks"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_create_all_five_habit_types_and_schedules(client, app):
    user = _login_user(client, email="habits5@example.com")
    identity = Identity(user_id=user.id, name="I am a disciplined learner.", category="learning")
    db.session.add(identity)
    db.session.commit()

    new_page = client.get("/habits/new")
    assert new_page.status_code == 200
    csrf = extract_csrf_token(new_page.get_data(as_text=True))

    # 1. Quantity habit with specific weekdays + Four Laws fields via HTTP POST
    qty_resp = client.post(
        "/habits/new",
        data={
            "csrf_token": csrf,
            "title": "Read 10 pages",
            "description": "Thoughtful non-fiction reading.",
            "category": "reading_thinking",
            "identity_id": str(identity.id),
            "habit_type": "quantity",
            "start_date": "2026-12-01",
            "status": "active",
            "target_value": "10",
            "target_unit": "pages",
            "minimum_version": "Read 1 page",
            "difficulty": "easy",
            "schedule_type": "specific_weekdays",
            "weekdays": ["1", "4", "16"],  # Mon, Wed, Fri
            "preferred_time": "21:00",
            "reminder_enabled": "y",
            "reminder_time": "20:50",
            "cue_trigger": "After making evening tea",
            "cue_location": "Reading chair",
            "routine_steps": "Sit with tea, silence phone, read 10 pages",
            "motivation_note": "Unwinds my mind without screens",
            "environment_setup": "Keep book on the armchair",
            "reward_note": "Enjoy warm herbal tea while reading",
        },
        follow_redirects=True,
    )
    assert qty_resp.status_code == 200
    assert b"Read 10 pages" in qty_resp.data
    assert b"Mon, Wed, Fri at 21:00" in qty_resp.data

    # 2. Completion, 3. Duration, 4. Frequency, 5. Abstinence (with bad-habit redesign)
    completion = create_habit(
        user.id,
        title="Make bed",
        minimum_version="Straighten pillow",
        habit_type="completion",
        schedule_type="daily",
    )
    duration = create_habit(
        user.id,
        title="Study programming",
        minimum_version="Open IDE and read 1 test",
        habit_type="duration",
        target_value=45,
        target_unit="minutes",
        schedule_type="times_per_week",
        times_per_week=5,
    )
    frequency = create_habit(
        user.id,
        title="Practice English speaking",
        minimum_version="Speak 2 sentences aloud",
        habit_type="frequency",
        target_value=2,
        target_unit="sessions",
        schedule_type="interval_days",
        interval_days=2,
    )
    abstinence = create_habit(
        user.id,
        title="No phone scrolling after 10 PM",
        minimum_version="Plug phone in outside bedroom",
        habit_type="abstinence",
        bad_habit_trigger="Feeling bored or tired in bed",
        environment_change="Move charger to kitchen counter",
        friction_plan="Enable downtime lock at 22:00",
        alternative_behavior="Read 1 page of paper book",
    )

    assert completion.habit_type == "completion"
    assert duration.target_display == "45 minutes"
    assert frequency.schedule_summary == "Every 2 days"
    assert abstinence.bad_habit_trigger == "Feeling bored or tired in bed"
    assert abstinence.alternative_behavior == "Read 1 page of paper book"


def test_validation_rejects_invalid_schedule_and_missing_target(client, app):
    user = _login_user(client, email="validate@example.com")
    csrf = extract_csrf_token(client.get("/habits/new").get_data(as_text=True))

    # Duration habit without target_value -> 400
    bad_target = client.post(
        "/habits/new",
        data={
            "csrf_token": csrf,
            "title": "Deep focus",
            "category": "craft_work",
            "identity_id": "0",
            "habit_type": "duration",
            "start_date": "2026-12-11",
            "status": "active",
            "minimum_version": "Work 2 minutes",
            "difficulty": "moderate",
            "schedule_type": "daily",
        },
    )
    assert bad_target.status_code == 400
    assert b"Duration habits require a numeric target" in bad_target.data

    # Specific weekdays with no days chosen -> 400
    bad_days = client.post(
        "/habits/new",
        data={
            "csrf_token": csrf,
            "title": "Morning walk",
            "category": "health_fitness",
            "identity_id": "0",
            "habit_type": "completion",
            "start_date": "2026-12-11",
            "status": "active",
            "minimum_version": "Walk 2 minutes",
            "difficulty": "easy",
            "schedule_type": "specific_weekdays",
        },
    )
    assert bad_days.status_code == 400
    assert b"Select at least one weekday" in bad_days.data


def test_non_destructive_history_across_target_reschedule_pause_archive(client, app):
    """Critical invariant: changing target, rescheduling, pausing, or archiving never alters past logs."""
    user = _login_user(client, email="history@example.com")
    identity = Identity(user_id=user.id, name="I am a consistent reader.", category="reading_thinking")
    db.session.add(identity)
    db.session.commit()

    habit = create_habit(
        user.id,
        title="Read daily",
        identity_id=identity.id,
        habit_type="quantity",
        start_date=date(2026, 12, 1),
        target_value=10,
        target_unit="pages",
        minimum_version="Read 1 page",
        schedule_type="daily",
        reward_note="Enjoy quiet tea",
    )

    # 1. Record historical practice log at original target (10 pages / 1 page min)
    detail_html = client.get(f"/habits/{habit.id}").get_data(as_text=True)
    csrf = extract_csrf_token(detail_html)
    log_resp = client.post(
        f"/habits/{habit.id}/practice",
        data={
            "log-csrf_token": csrf,
            "log-log_date": "2026-12-05",
            "log-status": "completed",
            "log-achieved_value": "12",
            "log-obstacle_tag": "",
            "log-note": "Finished chapter 1.",
            "log-add_to_evidence": "y",
        },
        follow_redirects=True,
    )
    assert log_resp.status_code == 200
    assert b"Enjoy quiet tea" in log_resp.data
    assert db.session.query(MasteryEvidence).filter_by(habit_id=habit.id).count() == 1

    # 2. Change target to 25 pages / 5 pages minimum
    target_page = client.get(f"/habits/{habit.id}/target")
    csrf = extract_csrf_token(target_page.get_data(as_text=True))
    target_resp = client.post(
        f"/habits/{habit.id}/target",
        data={
            "csrf_token": csrf,
            "target_value": "25",
            "target_unit": "pages",
            "minimum_version": "Read 5 pages",
            "difficulty": "challenging",
            "change_reason": "Building deeper reading endurance",
        },
        follow_redirects=True,
    )
    assert target_resp.status_code == 200

    # 3. Reschedule from daily to 4x/week effective 2026-12-10
    resched_page = client.get(f"/habits/{habit.id}/reschedule")
    csrf = extract_csrf_token(resched_page.get_data(as_text=True))
    resched_resp = client.post(
        f"/habits/{habit.id}/reschedule",
        data={
            "csrf_token": csrf,
            "schedule_type": "times_per_week",
            "times_per_week": "4",
            "effective_from": "2026-12-10",
            "change_note": "More realistic for travel week",
        },
        follow_redirects=True,
    )
    assert resched_resp.status_code == 200

    # 4. Pause then archive habit
    csrf = extract_csrf_token(resched_resp.get_data(as_text=True))
    client.post(f"/habits/{habit.id}/status", data={"csrf_token": csrf, "status": "paused"})
    client.post(f"/habits/{habit.id}/status", data={"csrf_token": csrf, "status": "archived"})

    # Verify historical log kept its exact original snapshots
    past_log = db.session.query(HabitLog).filter_by(habit_id=habit.id, log_date=date(2026, 12, 5)).one()
    assert past_log.target_snapshot_value == 10.0
    assert past_log.target_snapshot_unit == "pages"
    assert past_log.minimum_version_snapshot == "Read 1 page"
    assert past_log.achieved_value == 12.0

    # Verify effective-dated schedule timeline preserved both schedules
    schedules = (
        db.session.query(HabitSchedule)
        .filter_by(habit_id=habit.id)
        .order_by(HabitSchedule.effective_from.asc())
        .all()
    )
    assert len(schedules) == 2
    assert schedules[0].schedule_type == "daily"
    assert schedules[0].effective_to == date(2026, 12, 9)
    assert schedules[1].schedule_type == "times_per_week"
    assert schedules[1].effective_to is None

    # Verify revisions recorded created + target_change + reschedule + 2 status_change entries
    revisions = db.session.query(HabitRevision).filter_by(habit_id=habit.id).all()
    assert len(revisions) == 5


def test_habit_stacking_chains_and_cycle_prevention(client, app):
    user = _login_user(client, email="stacker@example.com")
    h1 = create_habit(user.id, title="Read 10 pages", minimum_version="1 page", cue_trigger="After breakfast")
    h2 = create_habit(user.id, title="Study programming", minimum_version="5 lines")
    h3 = create_habit(user.id, title="Practice English", minimum_version="2 sentences")

    # Connect h1 -> h2 via HTTP POST
    stacks_page = client.get("/habits/stacks")
    assert stacks_page.status_code == 200
    csrf = extract_csrf_token(stacks_page.get_data(as_text=True))

    add_resp = client.post(
        "/habits/stacks/add",
        data={
            "csrf_token": csrf,
            "anchor_habit_id": str(h1.id),
            "stacked_habit_id": str(h2.id),
            "transition_cue": "After closing my book",
        },
        follow_redirects=True,
    )
    assert add_resp.status_code == 200
    assert b"Read 10 pages" in add_resp.data
    assert b"Study programming" in add_resp.data

    # Connect h2 -> h3
    add_habit_stack(
        user.id,
        anchor_habit_id=h2.id,
        stacked_habit_id=h3.id,
        transition_cue="After finishing coding session",
    )

    chains_page = client.get("/habits/stacks")
    assert b"Practice English" in chains_page.data

    # Self-stack and circular loop h3 -> h1 must be rejected
    try:
        add_habit_stack(user.id, anchor_habit_id=h1.id, stacked_habit_id=h1.id)
        raise AssertionError("Expected self-stack error")
    except HabitServiceError:
        pass

    try:
        add_habit_stack(user.id, anchor_habit_id=h3.id, stacked_habit_id=h1.id)
        raise AssertionError("Expected circular loop error")
    except HabitServiceError as exc:
        assert "circular" in str(exc).lower()

    # Remove a stack link cleanly without deleting the habits
    stack = db.session.query(HabitStack).filter_by(anchor_habit_id=h1.id).one()
    csrf = extract_csrf_token(chains_page.get_data(as_text=True))
    rm_resp = client.post(
        f"/habits/stacks/{stack.id}/remove",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert rm_resp.status_code == 200
    assert db.session.query(Habit).count() == 3
    assert db.session.query(HabitStack).count() == 1


def test_habit_cross_user_isolation(client, app):
    owner = User(email="habitowner@example.com", display_name="Owner", onboarding_completed=True)
    owner.set_password("StrongPassword123!")
    db.session.add(owner)
    db.session.flush()

    owner_identity = Identity(user_id=owner.id, name="Owner Identity")
    db.session.add(owner_identity)
    db.session.commit()

    owner_habit = create_habit(owner.id, title="Owner Habit", minimum_version="2 min")

    other = _login_user(client, email="other@example.com", display_name="Other")
    other_habit = create_habit(other.id, title="Other Habit", minimum_version="2 min")

    csrf = extract_csrf_token(client.get("/habits/").get_data(as_text=True))

    assert client.get(f"/habits/{owner_habit.id}").status_code == 404
    assert client.get(f"/habits/{owner_habit.id}/edit").status_code == 404
    assert client.get(f"/habits/{owner_habit.id}/reschedule").status_code == 404
    assert client.get(f"/habits/{owner_habit.id}/target").status_code == 404
    assert (
        client.post(
            f"/habits/{owner_habit.id}/status",
            data={"csrf_token": csrf, "status": "archived"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/habits/{owner_habit.id}/practice",
            data={"log-csrf_token": csrf, "log-log_date": "2026-12-11", "log-status": "completed"},
        ).status_code
        == 404
    )

    try:
        add_habit_stack(other.id, anchor_habit_id=other_habit.id, stacked_habit_id=owner_habit.id)
        raise AssertionError("Expected HabitNotFoundError for cross-user stack")
    except HabitNotFoundError:
        pass
