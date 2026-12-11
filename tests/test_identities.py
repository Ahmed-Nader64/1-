"""Integration tests for the Identity Management System and cross-user isolation."""

from __future__ import annotations

from app.extensions import db
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.user import User
from app.services.identity_service import IdentityNotFoundError, connect_existing_habit
from tests.conftest import extract_csrf_token


def _create_and_login_user(client, *, email: str, display_name: str = "Tester") -> User:
    user = User(email=email, display_name=display_name, onboarding_completed=True)
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf_token = extract_csrf_token(client.get("/login").get_data(as_text=True))
    resp = client.post(
        "/login",
        data={
            "csrf_token": csrf_token,
            "email": email,
            "password": "StrongPassword123!",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 302
    return user


def test_identity_routes_require_authentication(client):
    for path in ("/identities/", "/identities/new", "/identities/1"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_identity_crud_evolve_archive_and_restore(client, app):
    _create_and_login_user(client, email="learner@example.com")

    # Create identity
    new_page = client.get("/identities/new")
    assert new_page.status_code == 200
    csrf = extract_csrf_token(new_page.get_data(as_text=True))

    create_resp = client.post(
        "/identities/new",
        data={
            "csrf_token": csrf,
            "name": "I am a disciplined learner.",
            "category": "learning",
            "status": "active",
            "color_hex": "#1E40AF",
            "description": "I practice deliberate study daily.",
            "why_it_matters": "Deep skill compounds over years.",
            "who_it_serves": "My future self and teammates.",
            "supporting_behaviors": "Study 20 minutes before messages\nSummarize key ideas",
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b"I am a disciplined learner." in create_resp.data
    assert b"Deep skill compounds over years." in create_resp.data

    identity = db.session.query(Identity).one()
    assert identity.category == "learning"
    assert identity.behavior_list == [
        "Study 20 minutes before messages",
        "Summarize key ideas",
    ]

    # Edit & evolve identity
    edit_page = client.get(f"/identities/{identity.id}/edit")
    assert edit_page.status_code == 200
    csrf = extract_csrf_token(edit_page.get_data(as_text=True))

    edit_resp = client.post(
        f"/identities/{identity.id}/edit",
        data={
            "csrf_token": csrf,
            "name": "I am a curious, deliberate learner.",
            "category": "learning",
            "status": "evolving",
            "color_hex": "#0F766E",
            "description": "Refined focus on teaching what I learn.",
            "why_it_matters": "Clarity through practice.",
            "who_it_serves": "Students and peers.",
            "supporting_behaviors": "Study 25 minutes\nExplain one concept in writing",
        },
        follow_redirects=True,
    )
    assert edit_resp.status_code == 200
    assert b"I am a curious, deliberate learner." in edit_resp.data

    db.session.refresh(identity)
    assert identity.status == "evolving"
    assert identity.is_active is True

    # Archive identity
    csrf = extract_csrf_token(edit_resp.get_data(as_text=True))
    archive_resp = client.post(
        f"/identities/{identity.id}/archive",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert archive_resp.status_code == 200

    db.session.refresh(identity)
    assert identity.status == "archived"
    assert identity.is_active is False

    # Appears in archived view, not active view
    active_list = client.get("/identities/?view=active")
    assert b"I am a curious, deliberate learner." not in active_list.data
    archived_list = client.get("/identities/?view=archived")
    assert b"I am a curious, deliberate learner." in archived_list.data

    # Restore identity
    detail_page = client.get(f"/identities/{identity.id}")
    csrf = extract_csrf_token(detail_page.get_data(as_text=True))
    restore_resp = client.post(
        f"/identities/{identity.id}/restore",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert restore_resp.status_code == 200
    db.session.refresh(identity)
    assert identity.status == "active"
    assert identity.is_active is True


def test_connect_habits_and_record_identity_evidence(client, app):
    user = _create_and_login_user(client, email="reader@example.com")
    identity = Identity(
        user_id=user.id,
        name="I am a consistent reader.",
        category="reading_thinking",
        color_hex="#0F766E",
    )
    existing_unlinked = Habit(
        user_id=user.id,
        identity_id=None,
        title="Morning notes review",
        minimum_version="Read 1 highlight",
    )
    db.session.add_all([identity, existing_unlinked])
    db.session.commit()

    # 1. Create and connect a new habit from the identity detail page
    detail_html = client.get(f"/identities/{identity.id}").get_data(as_text=True)
    csrf = extract_csrf_token(detail_html)

    new_habit_resp = client.post(
        f"/identities/{identity.id}/habits/new",
        data={
            "new_habit-csrf_token": csrf,
            "new_habit-title": "Read 10 pages before sleep",
            "new_habit-minimum_version": "Read 1 page",
            "new_habit-schedule_type": "daily",
            "new_habit-cue_trigger": "After evening tea",
            "new_habit-cue_location": "Armchair",
        },
        follow_redirects=True,
    )
    assert new_habit_resp.status_code == 200
    assert b"Read 10 pages before sleep" in new_habit_resp.data

    created_habit = db.session.query(Habit).filter_by(title="Read 10 pages before sleep").one()
    assert created_habit.identity_id == identity.id

    # 2. Link an existing unlinked habit
    csrf = extract_csrf_token(new_habit_resp.get_data(as_text=True))
    link_resp = client.post(
        f"/identities/{identity.id}/habits/link",
        data={
            "link_habit-csrf_token": csrf,
            "link_habit-habit_id": str(existing_unlinked.id),
        },
        follow_redirects=True,
    )
    assert link_resp.status_code == 200
    assert b"Morning notes review" in link_resp.data
    db.session.refresh(existing_unlinked)
    assert existing_unlinked.identity_id == identity.id

    # 3. Record behavioral evidence linked to the habit
    csrf = extract_csrf_token(link_resp.get_data(as_text=True))
    ev_resp = client.post(
        f"/identities/{identity.id}/evidence",
        data={
            "ev-csrf_token": csrf,
            "ev-summary": "Read 14 pages after a tiring workday instead of scrolling.",
            "ev-evidence_date": "2026-12-11",
            "ev-habit_id": str(created_habit.id),
            "ev-note": "Leaving the book on my pillow made starting effortless.",
        },
        follow_redirects=True,
    )
    assert ev_resp.status_code == 200
    assert b"Read 14 pages after a tiring workday" in ev_resp.data

    evidence = db.session.query(MasteryEvidence).one()
    assert evidence.identity_id == identity.id
    assert evidence.habit_id == created_habit.id

    # 4. Disconnect a habit without deleting it
    csrf = extract_csrf_token(ev_resp.get_data(as_text=True))
    disc_resp = client.post(
        f"/identities/{identity.id}/habits/{existing_unlinked.id}/disconnect",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert disc_resp.status_code == 200
    db.session.refresh(existing_unlinked)
    assert existing_unlinked.identity_id is None

    # 5. Delete evidence entry
    csrf = extract_csrf_token(disc_resp.get_data(as_text=True))
    del_ev_resp = client.post(
        f"/identities/{identity.id}/evidence/{evidence.id}/delete",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert del_ev_resp.status_code == 200
    assert db.session.query(MasteryEvidence).count() == 0


def test_identity_cross_user_isolation(client, app):
    # Create User A with an identity, habit, and evidence
    user_a = User(email="owner@example.com", display_name="Owner", onboarding_completed=True)
    user_a.set_password("StrongPassword123!")
    db.session.add(user_a)
    db.session.flush()

    id_a = Identity(user_id=user_a.id, name="Owner Private Identity", category="learning")
    habit_a = Habit(user_id=user_a.id, title="Owner Habit", minimum_version="2 min")
    db.session.add_all([id_a, habit_a])
    db.session.flush()

    ev_a = MasteryEvidence(
        user_id=user_a.id,
        identity_id=id_a.id,
        evidence_date="2026-12-11" if False else db.func.current_date(),
        summary="Owner evidence",
    )
    db.session.add(ev_a)
    db.session.commit()

    # Log in as User B
    user_b = _create_and_login_user(client, email="attacker@example.com", display_name="User B")
    id_b = Identity(user_id=user_b.id, name="User B Identity", category="health_fitness")
    db.session.add(id_b)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/identities/").get_data(as_text=True))

    # User B cannot access or mutate User A's identity
    assert client.get(f"/identities/{id_a.id}").status_code == 404
    assert client.get(f"/identities/{id_a.id}/edit").status_code == 404
    assert client.post(f"/identities/{id_a.id}/archive", data={"csrf_token": csrf}).status_code == 404
    assert client.post(f"/identities/{id_a.id}/restore", data={"csrf_token": csrf}).status_code == 404
    assert (
        client.post(
            f"/identities/{id_a.id}/habits/new",
            data={
                "new_habit-csrf_token": csrf,
                "new_habit-title": "Injected",
                "new_habit-minimum_version": "2m",
                "new_habit-schedule_type": "daily",
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/identities/{id_a.id}/evidence/{ev_a.id}/delete",
            data={"csrf_token": csrf},
        ).status_code
        == 404
    )

    # User B cannot link User A's habit to User B's identity (blocked by form choices and service layer)
    cross_link_resp = client.post(
        f"/identities/{id_b.id}/habits/link",
        data={
            "link_habit-csrf_token": csrf,
            "link_habit-habit_id": str(habit_a.id),
        },
    )
    assert cross_link_resp.status_code in (400, 404)
    db.session.refresh(habit_a)
    assert habit_a.identity_id is None

    try:
        connect_existing_habit(user_b.id, id_b.id, habit_a.id)
        raise AssertionError("Expected IdentityNotFoundError for cross-user habit link")
    except IdentityNotFoundError:
        pass
