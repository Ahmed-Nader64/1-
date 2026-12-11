"""Comprehensive tests for the modular Psychological Development Engine."""

from __future__ import annotations

from datetime import date, timedelta
import html

from app.extensions import db
from app.models.goal import Goal
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.psychology import (
    DailyReflection,
    DiscomfortChallenge,
    ImplementationIntention,
    SelfEfficacyRecord,
)
from app.models.user import User
from app.services.commitment_service import create_commitment, fulfill_commitment
from app.services.habit_service import create_habit, record_habit_practice
from app.services.psychology import REGISTERED_MODULES
from app.services.psychology.self_efficacy import compare_past_vs_current_performance
from tests.conftest import extract_csrf_token


def _login_user(client, *, email: str) -> User:
    user = User(email=email, display_name="PsychUser", onboarding_completed=True)
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": email, "password": "StrongPassword123!"},
    )
    return user


def test_growth_hub_and_auth_guards(client, app):
    for path in (
        "/growth/",
        "/growth/evidence",
        "/growth/self-efficacy",
        "/growth/intentions",
        "/growth/challenges",
        "/growth/reflections",
        "/growth/motivation",
    ):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]

    _login_user(client, email="hub@example.com")
    hub = client.get("/growth/")
    assert hub.status_code == 200
    assert b"not clinical or psychological diagnostic instruments" in hub.data
    assert len(REGISTERED_MODULES) == 6
    for mod in REGISTERED_MODULES:
        assert html.escape(mod.title).encode() in hub.data


def test_identity_evidence_connects_habits_commitments_and_challenges(client, app):
    user = _login_user(client, email="evidence@example.com")
    identity = Identity(user_id=user.id, name="I am a disciplined learner.", category="learning")
    db.session.add(identity)
    db.session.commit()

    habit = create_habit(user.id, title="Study algorithms", minimum_version="Read 1 problem", identity_id=identity.id)
    record_habit_practice(user.id, habit.id, log_date=date(2026, 12, 10), status="completed")

    comm = create_commitment(
        user.id,
        title="Complete module notes",
        success_criteria="Notes saved",
        due_date=date(2026, 12, 11),
        identity_id=identity.id,
    )
    fulfill_commitment(user.id, comm.id, fulfillment_date=date(2026, 12, 11), add_to_evidence=False)

    ev_page = client.get(f"/growth/evidence?identity_id={identity.id}")
    assert ev_page.status_code == 200
    assert b"Study algorithms" in ev_page.data
    assert b"Complete module notes" in ev_page.data


def test_self_efficacy_records_and_past_vs_current_comparison(client, app):
    user = _login_user(client, email="efficacy@example.com")
    identity = Identity(user_id=user.id, name="I am a consistent builder.", category="craft_work")
    db.session.add(identity)
    db.session.commit()

    ref_date = date(2026, 12, 11)
    habit = create_habit(
        user.id,
        title="Code practice",
        minimum_version="5 lines",
        start_date=ref_date - timedelta(days=30),
        identity_id=identity.id,
    )

    # Previous 14-day window: 1 show-up
    record_habit_practice(
        user.id,
        habit.id,
        log_date=ref_date - timedelta(days=20),
        status="completed",
        experienced_difficulty=4,
    )
    # Current 14-day window: 3 show-ups (2 difficult)
    for offset in (1, 2, 3):
        record_habit_practice(
            user.id,
            habit.id,
            log_date=ref_date - timedelta(days=offset),
            status="completed",
            experienced_difficulty=5 if offset <= 2 else 3,
        )

    # Log achievement via HTTP POST
    page = client.get("/growth/self-efficacy")
    csrf = extract_csrf_token(page.get_data(as_text=True))
    post_resp = client.post(
        "/growth/self-efficacy",
        data={
            "csrf_token": csrf,
            "title": "Solved hard concurrency bug independently",
            "record_type": "difficult_task",
            "record_date": ref_date.isoformat(),
            "difficulty_faced": "5",
            "identity_id": str(identity.id),
            "habit_id": str(habit.id),
            "what_helped": "Broke the problem into small reproducible tests.",
            "ability_growth_note": "A month ago I would have given up early.",
            "also_add_identity_evidence": "y",
        },
        follow_redirects=True,
    )
    assert post_resp.status_code == 200
    assert b"Solved hard concurrency bug independently" in post_resp.data
    assert db.session.query(SelfEfficacyRecord).count() == 1
    assert db.session.query(MasteryEvidence).filter_by(identity_id=identity.id).count() == 1

    comparison = compare_past_vs_current_performance(user.id, window_days=14, reference_date=ref_date)
    assert comparison["previous"]["habit_show_ups"] == 1
    assert comparison["current"]["habit_show_ups"] == 3
    assert comparison["deltas"]["habit_show_ups"] == 2
    assert comparison["current"]["difficult_tasks_completed"] == 3  # 2 difficult habit logs + 1 difficult_task record


def test_implementation_intentions_lifecycle(client, app):
    user = _login_user(client, email="intentions@example.com")
    habit = create_habit(user.id, title="Evening reading", minimum_version="1 page")

    page = client.get("/growth/intentions")
    csrf = extract_csrf_token(page.get_data(as_text=True))
    resp = client.post(
        "/growth/intentions",
        data={
            "csrf_token": csrf,
            "trigger_situation": "When I pour my evening tea at 9 PM",
            "intended_behavior": "I will read 10 pages in my armchair",
            "location": "Living room armchair",
            "planned_time": "21:00",
            "alternative_plan": "If traveling, read 2 pages on my e-reader before sleep",
            "identity_id": "0",
            "habit_id": str(habit.id),
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    assert b"When I pour my evening tea at 9 PM" in resp.data

    intention = db.session.query(ImplementationIntention).one()
    csrf = extract_csrf_token(resp.get_data(as_text=True))

    use_resp = client.post(
        f"/growth/intentions/{intention.id}/use",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert use_resp.status_code == 200
    db.session.refresh(intention)
    assert intention.times_used == 1
    assert intention.last_used_date is not None

    pause_resp = client.post(
        f"/growth/intentions/{intention.id}/status",
        data={"csrf_token": csrf, "status": "paused"},
        follow_redirects=True,
    )
    assert pause_resp.status_code == 200
    db.session.refresh(intention)
    assert intention.status == "paused"


def test_discomfort_challenges_completed_and_skipped_wisely(client, app):
    user = _login_user(client, email="challenges@example.com")
    identity = Identity(user_id=user.id, name="I am physically active.", category="health_fitness")
    db.session.add(identity)
    db.session.commit()

    page = client.get("/growth/challenges")
    csrf = extract_csrf_token(page.get_data(as_text=True))

    # 1. Create and complete a healthy challenge
    c_resp = client.post(
        "/growth/challenges",
        data={
            "csrf_token": csrf,
            "title": "Start studying despite low motivation",
            "planned_date": "2026-12-11",
            "identity_id": str(identity.id),
            "resistance_expected": "Desire to check feeds first",
            "healthy_boundary": "Stop if genuinely fatigued; 15 min minimum",
        },
        follow_redirects=True,
    )
    assert c_resp.status_code == 200
    ch1 = db.session.query(DiscomfortChallenge).one()

    csrf = extract_csrf_token(c_resp.get_data(as_text=True))
    res1 = client.post(
        f"/growth/challenges/{ch1.id}/resolve",
        data={
            "res-csrf_token": csrf,
            "res-status": "completed",
            "res-reflection_after": "Resistance faded after the first 3 minutes.",
            "res-add_to_efficacy": "y",
        },
        follow_redirects=True,
    )
    assert res1.status_code == 200
    db.session.refresh(ch1)
    assert ch1.status == "completed"
    assert db.session.query(SelfEfficacyRecord).count() == 1
    assert db.session.query(MasteryEvidence).count() == 1

    # 2. Create a second challenge and choose skipped_wisely (healthy rest boundary)
    csrf = extract_csrf_token(res1.get_data(as_text=True))
    c2_resp = client.post(
        "/growth/challenges",
        data={
            "csrf_token": csrf,
            "title": "Exercise according to the planned schedule",
            "planned_date": "2026-12-11",
            "identity_id": str(identity.id),
            "healthy_boundary": "Skip if experiencing fever or sharp joint pain",
        },
        follow_redirects=True,
    )
    ch2 = (
        db.session.query(DiscomfortChallenge)
        .filter(DiscomfortChallenge.id != ch1.id)
        .one()
    )
    csrf = extract_csrf_token(c2_resp.get_data(as_text=True))
    res2 = client.post(
        f"/growth/challenges/{ch2.id}/resolve",
        data={
            "res-csrf_token": csrf,
            "res-status": "skipped_wisely",
            "res-reflection_after": "Slept 4 hours; rested instead of risking injury.",
        },
        follow_redirects=True,
    )
    assert res2.status_code == 200
    assert b"protecting health and energy is sound self-regulation" in res2.data
    db.session.refresh(ch2)
    assert ch2.status == "skipped_wisely"


def test_daily_reflection_prompts_upsert_and_promotion(client, app):
    user = _login_user(client, email="reflect@example.com")
    page = client.get("/growth/reflections/2026-12-11")
    assert page.status_code == 200
    csrf = extract_csrf_token(page.get_data(as_text=True))

    post1 = client.post(
        "/growth/reflections/2026-12-11",
        data={
            "csrf_token": csrf,
            "reflection_date": "2026-12-11",
            "acted_on_priorities": "mostly",
            "priorities_note": "Protected morning coding block.",
            "what_challenged_me": "Afternoon meeting fatigue.",
            "what_i_learned": "Morning blocks work far better for demanding work.",
            "accomplished_despite_resistance": "Completed 20-minute review after work.",
            "tomorrow_improvement": "Put phone in another room before 9 AM.",
            "energy_level": "3",
            "autonomy_feeling": "4",
            "promote_resistance_win": "y",
        },
        follow_redirects=True,
    )
    assert post1.status_code == 200
    assert db.session.query(DailyReflection).count() == 1
    assert db.session.query(SelfEfficacyRecord).count() == 1

    # Upsert same date updates existing row without duplicate error
    csrf = extract_csrf_token(post1.get_data(as_text=True))
    post2 = client.post(
        "/growth/reflections/2026-12-11",
        data={
            "csrf_token": csrf,
            "reflection_date": "2026-12-11",
            "acted_on_priorities": "yes",
            "tomorrow_improvement": "Start with 10-min outline.",
        },
        follow_redirects=True,
    )
    assert post2.status_code == 200
    assert db.session.query(DailyReflection).count() == 1
    ref = db.session.query(DailyReflection).one()
    assert ref.acted_on_priorities == "yes"


def test_motivation_support_meaningful_goals_and_isolation(client, app):
    owner = _login_user(client, email="motive@example.com")
    identity = Identity(
        user_id=owner.id,
        name="I am a disciplined learner.",
        why_it_matters="Mastery brings calm confidence.",
    )
    db.session.add(identity)
    db.session.commit()

    page = client.get("/growth/motivation")
    assert page.status_code == 200
    csrf = extract_csrf_token(page.get_data(as_text=True))

    create_resp = client.post(
        "/growth/motivation",
        data={
            "csrf_token": csrf,
            "title": "Build FORGE cleanly",
            "identity_id": str(identity.id),
            "target_date": "2026-12-31",
            "why_it_matters": "Deepen software architecture craftsmanship.",
            "description": "Deliver tested behavioral modules.",
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b"Build FORGE cleanly" in create_resp.data
    goal = db.session.query(Goal).one()

    csrf = extract_csrf_token(create_resp.get_data(as_text=True))
    comp_resp = client.post(
        f"/growth/motivation/goals/{goal.id}/complete",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert comp_resp.status_code == 200
    db.session.refresh(goal)
    assert goal.status == "completed"
    assert db.session.query(SelfEfficacyRecord).filter_by(record_type="achievement").count() == 1

    # Cross-user isolation
    csrf_out = extract_csrf_token(comp_resp.get_data(as_text=True))
    client.post("/logout", data={"csrf_token": csrf_out})

    _login_user(client, email="attacker2@example.com")
    csrf2 = extract_csrf_token(client.get("/growth/").get_data(as_text=True))

    eff = db.session.query(SelfEfficacyRecord).first()
    assert client.post(f"/growth/self-efficacy/{eff.id}/delete", data={"csrf_token": csrf2}).status_code == 404
    assert client.post(f"/growth/motivation/goals/{goal.id}/complete", data={"csrf_token": csrf2}).status_code == 404
