"""Integration tests for the 4-step Onboarding experience."""

from __future__ import annotations

from app.extensions import db
from app.models.identity import Identity
from app.models.onboarding import OnboardingProfile
from app.models.user import User
from tests.conftest import extract_csrf_token


def _register_user(client, email: str = "newcomer@example.com") -> User:
    csrf = extract_csrf_token(client.get("/register").get_data(as_text=True))
    resp = client.post(
        "/register",
        data={
            "csrf_token": csrf,
            "display_name": "Newcomer",
            "email": email,
            "password": "StrongPassword123!",
            "confirm_password": "StrongPassword123!",
            "timezone": "UTC",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    assert "/onboarding/step/1" in resp.headers["Location"]
    return db.session.query(User).filter_by(email=email).one()


def test_full_four_step_onboarding_flow(client, app):
    user = _register_user(client)
    assert user.onboarding_completed is False

    # Step 1: Add one desired identity (not forced to add many)
    step1 = client.get("/onboarding/step/1")
    assert step1.status_code == 200
    csrf = extract_csrf_token(step1.get_data(as_text=True))

    add_resp = client.post(
        "/onboarding/step/1",
        data={
            "csrf_token": csrf,
            "name": "I am physically active.",
            "category": "health_fitness",
            "color_hex": "#2F855A",
            "why_it_matters": "Steady energy for work and family.",
            "supporting_behaviors": "Walk 15 minutes after lunch",
        },
        follow_redirects=True,
    )
    assert add_resp.status_code == 200
    assert b"I am physically active." in add_resp.data
    assert db.session.query(Identity).filter_by(user_id=user.id).count() == 1

    # Step 2: Select areas of development
    step2 = client.get("/onboarding/step/2")
    assert step2.status_code == 200
    csrf = extract_csrf_token(step2.get_data(as_text=True))

    step2_post = client.post(
        "/onboarding/step/2",
        data={
            "csrf_token": csrf,
            "areas": ["health_energy", "consistency_routines"],
            "custom_area": "Evening wind-down",
        },
        follow_redirects=True,
    )
    assert step2_post.status_code == 200
    assert b"What usually gets in the way?" in step2_post.data

    # Step 3: Identify current challenges
    csrf = extract_csrf_token(step2_post.get_data(as_text=True))
    step3_post = client.post(
        "/onboarding/step/3",
        data={
            "csrf_token": csrf,
            "challenges": ["over_scoping", "low_energy"],
            "challenge_notes": "Afternoons feel scattered after back-to-back calls.",
        },
        follow_redirects=True,
    )
    assert step3_post.status_code == 200
    assert b"Define 1" in step3_post.data

    # Step 4: Define initial priorities and complete
    csrf = extract_csrf_token(step3_post.get_data(as_text=True))
    step4_post = client.post(
        "/onboarding/step/4",
        data={
            "csrf_token": csrf,
            "priority_1": "Walk 15 minutes after lunch",
            "priority_2": "Close laptop by 6:30 PM",
            "priority_3": "",
        },
        follow_redirects=True,
    )
    assert step4_post.status_code == 200
    assert b"I am physically active." in step4_post.data
    assert b"Walk 15 minutes after lunch" in step4_post.data

    db.session.refresh(user)
    assert user.onboarding_completed is True

    profile = db.session.query(OnboardingProfile).filter_by(user_id=user.id).one()
    assert profile.development_areas == ["health_energy", "consistency_routines"]
    assert profile.custom_area == "Evening wind-down"
    assert profile.current_challenges == ["over_scoping", "low_energy"]
    assert profile.initial_priorities == [
        "Walk 15 minutes after lunch",
        "Close laptop by 6:30 PM",
    ]
    assert profile.completed_at is not None


def test_onboarding_allows_zero_identities_and_skip(client, app):
    user = _register_user(client, email="autonomous@example.com")

    # User can proceed through Step 2..4 without creating any identities
    step2 = client.get("/onboarding/step/2")
    assert step2.status_code == 200

    # User can also skip setup cleanly
    csrf = extract_csrf_token(step2.get_data(as_text=True))
    skip_resp = client.post(
        "/onboarding/skip",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert skip_resp.status_code == 200
    assert b", Newcomer." in skip_resp.data

    db.session.refresh(user)
    assert user.onboarding_completed is True


def test_invalid_onboarding_step_returns_404(client, app):
    _register_user(client, email="stepcheck@example.com")
    assert client.get("/onboarding/step/5").status_code == 404
