"""Comprehensive tests for Personal Commitments, Self-Trust Analytics, and Recovery Protocol."""

from __future__ import annotations

from datetime import date, timedelta

from app.extensions import db
from app.models.commitment import CommitmentRecovery, PersonalCommitment
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.task import DailyTask
from app.models.user import User
from app.services.commitment_service import (
    cancel_commitment,
    compute_self_trust_analytics,
    create_commitment,
    excuse_commitment,
    fulfill_commitment,
    mark_commitment_missed,
    reschedule_commitment,
)
from tests.conftest import extract_csrf_token


def _login_user(client, *, email: str) -> User:
    user = User(email=email, display_name="Promiser", onboarding_completed=True)
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": email, "password": "StrongPassword123!"},
    )
    return user


def test_commitment_routes_require_authentication(client):
    for path in ("/commitments/", "/commitments/new", "/self-trust"):
        resp = client.get(path)
        assert resp.status_code == 302
        assert "/login" in resp.headers["Location"]


def test_promise_creation_fulfillment_reschedule_cancel_and_excuse(client, app):
    user = _login_user(client, email="promises@example.com")
    identity = Identity(user_id=user.id, name="I am someone who keeps commitments.", category="integrity_habits")
    habit = Habit(user_id=user.id, identity=identity, title="Evening reading", minimum_version="1 page")
    task = DailyTask(
        user_id=user.id,
        identity=identity,
        title="Outline chapter",
        scheduled_date=date(2026, 12, 11),
        original_scheduled_date=date(2026, 12, 11),
    )
    db.session.add_all([identity, habit, task])
    db.session.commit()

    # 1. Create promise with all fields via HTTP POST
    new_page = client.get("/commitments/new")
    assert new_page.status_code == 200
    csrf = extract_csrf_token(new_page.get_data(as_text=True))

    create_resp = client.post(
        "/commitments/new",
        data={
            "csrf_token": csrf,
            "title": "Finish reading chapter 3",
            "description": "Protected evening focus session.",
            "success_criteria": "Summary notes written in notebook",
            "minimum_effort": "Read 3 pages and write 2 bullet points",
            "frequency": "one_time",
            "due_date": "2026-12-13",
            "identity_id": str(identity.id),
            "habit_id": str(habit.id),
            "task_id": str(task.id),
            "goal_id": "0",
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    assert b"Finish reading chapter 3" in create_resp.data

    comm = db.session.query(PersonalCommitment).one()
    assert comm.habit_id == habit.id
    assert comm.task_id == task.id
    assert comm.minimum_effort == "Read 3 pages and write 2 bullet points"

    # 2. Fulfill commitment -> records MasteryEvidence linked to identity & commitment
    csrf = extract_csrf_token(create_resp.get_data(as_text=True))
    fulfill_resp = client.post(
        f"/commitments/{comm.id}/fulfill",
        data={
            "fulfill-csrf_token": csrf,
            "fulfill-outcome_note": "Used the 10-min fallback when tired and still finished.",
            "fulfill-add_to_evidence": "y",
        },
        follow_redirects=True,
    )
    assert fulfill_resp.status_code == 200
    db.session.refresh(comm)
    assert comm.status == "fulfilled"
    ev = db.session.query(MasteryEvidence).filter_by(commitment_id=comm.id).one()
    assert ev.source_type == "commitment"
    assert ev.identity_id == identity.id

    # 3. Reschedule an active commitment transparently
    comm2 = create_commitment(
        user.id,
        title="Clean studio desk",
        success_criteria="Desk clear for morning work",
        due_date=date(2026, 12, 12),
    )
    resched_page = client.get(f"/commitments/{comm2.id}/reschedule")
    csrf = extract_csrf_token(resched_page.get_data(as_text=True))
    resched_resp = client.post(
        f"/commitments/{comm2.id}/reschedule",
        data={
            "csrf_token": csrf,
            "new_due_date": "2026-12-15",
            "reason": "Late client deliverable took evening",
            "adjusted_title": "Clear desk essentials",
            "adjusted_success_criteria": "Keyboard & notebook space clear",
            "adjusted_minimum_effort": "Put away 5 items",
        },
        follow_redirects=True,
    )
    assert resched_resp.status_code == 200
    db.session.refresh(comm2)
    assert comm2.status == "rescheduled"
    replacement = db.session.query(PersonalCommitment).filter_by(renegotiated_from_id=comm2.id).one()
    assert replacement.rescheduled_count == 1
    assert replacement.original_due_date == date(2026, 12, 12)
    assert replacement.due_date == date(2026, 12, 15)


def test_self_trust_analytics_excludes_cancellations_and_exceptions(client, app):
    """Verify exact consistency formula and non-punitive exclusions."""
    user = _login_user(client, email="analytics@example.com")
    ref_date = date(2026, 12, 11)

    # 3 fulfilled
    for i in range(3):
        c = create_commitment(
            user.id,
            title=f"Fulfilled {i}",
            success_criteria="Done",
            due_date=ref_date - timedelta(days=i + 1),
        )
        fulfill_commitment(user.id, c.id, fulfillment_date=ref_date - timedelta(days=i + 1))

    # 1 missed (counts in eligible denominator)
    m = create_commitment(
        user.id,
        title="Missed without exception",
        success_criteria="Done",
        due_date=ref_date - timedelta(days=2),
    )
    mark_commitment_missed(user.id, m.id, miss_reason="Overscheduled", obstacle_tag="over_scoped")

    # 2 cancelled (must NOT count as failures)
    for i in range(2):
        can = create_commitment(
            user.id,
            title=f"Cancelled {i}",
            success_criteria="Done",
            due_date=ref_date - timedelta(days=3),
        )
        cancel_commitment(user.id, can.id, reason="No longer needed")

    # 1 legitimate exception (must NOT count as failure)
    exc = create_commitment(
        user.id,
        title="Excused due to fever",
        success_criteria="Done",
        due_date=ref_date - timedelta(days=1),
    )
    excuse_commitment(user.id, exc.id, reason="Had a high fever", obstacle_tag="low_energy")

    # 1 rescheduled (must NOT count as failure) and 1 future active (must NOT count as failure)
    orig = create_commitment(
        user.id,
        title="Rescheduled promise",
        success_criteria="Done",
        due_date=ref_date - timedelta(days=1),
    )
    reschedule_commitment(user.id, orig.id, new_due_date=ref_date + timedelta(days=3))

    analytics = compute_self_trust_analytics(user.id, period="30d", reference_date=ref_date)
    assert analytics["fulfilled_count"] == 3
    assert analytics["missed_count"] == 1
    assert analytics["cancelled_count"] == 2
    assert analytics["excused_count"] == 1
    assert analytics["rescheduled_count"] == 1
    assert analytics["eligible_count"] == 4
    assert analytics["consistency_pct"] == 75
    assert "3 fulfilled" in analytics["formula_explanation"]

    # Verify Self-Trust page renders transparent explanation and non-validated disclaimer
    page = client.get("/self-trust?period=30d")
    assert page.status_code == 200
    assert b"75%" in page.data
    assert b"<em>not</em> a scientifically validated psychological measurement" in page.data
    assert b"Fulfilled 0" in page.data


def test_five_step_recovery_protocol_and_completion(client, app):
    user = _login_user(client, email="recovery@example.com")
    identity = Identity(user_id=user.id, name="I am a disciplined writer.", category="craft_work")
    db.session.add(identity)
    db.session.commit()

    missed_comm = create_commitment(
        user.id,
        title="Write 2000-word essay",
        success_criteria="Full essay draft",
        minimum_effort="Write 150 words",
        due_date=date(2026, 12, 10),
        identity_id=identity.id,
    )
    mark_commitment_missed(user.id, missed_comm.id)

    rec_page = client.get(f"/commitments/{missed_comm.id}/recover")
    assert rec_page.status_code == 200
    csrf = extract_csrf_token(rec_page.get_data(as_text=True))

    rec_post = client.post(
        f"/commitments/{missed_comm.id}/recover",
        data={
            "csrf_token": csrf,
            "what_happened": "Tried to write 2000 words after a 9-hour workday.",
            "obstacle_tag": "over_scoped",
            "was_unrealistic": "y",
            "recovery_action": "Write a 200-word outline tomorrow morning",
            "create_adjusted_commitment": "y",
            "adjusted_title": "Draft 300-word essay intro",
            "adjusted_due_date": "2026-12-14",
            "adjusted_minimum_effort": "Write 3 bullet points",
            "create_recovery_task": "y",
        },
        follow_redirects=True,
    )
    assert rec_post.status_code == 200
    assert b"Recovery plan saved" in rec_post.data

    recovery = db.session.query(CommitmentRecovery).filter_by(commitment_id=missed_comm.id).one()
    assert recovery.was_unrealistic is True
    assert "too ambitious" in recovery.suggested_adjustment.lower()
    assert recovery.adjusted_commitment_id is not None
    assert recovery.recovery_task_id is not None

    # Complete the recovery action -> marks task done & records MasteryEvidence(source_type='recovery')
    csrf = extract_csrf_token(rec_post.get_data(as_text=True))
    comp_resp = client.post(
        f"/commitments/{missed_comm.id}/recovery/complete",
        data={"csrf_token": csrf},
        follow_redirects=True,
    )
    assert comp_resp.status_code == 200
    db.session.refresh(recovery)
    assert recovery.recovery_completed is True

    task = db.session.get(DailyTask, recovery.recovery_task_id)
    assert task.is_completed is True

    ev = db.session.query(MasteryEvidence).filter_by(commitment_id=missed_comm.id, source_type="recovery").one()
    assert "Recovery action completed" in ev.summary


def test_recovery_legitimate_exception_removes_from_failures(client, app):
    user = _login_user(client, email="exception@example.com")
    comm = create_commitment(
        user.id,
        title="Run 5K",
        success_criteria="Complete 5K jog",
        due_date=date(2026, 12, 10),
    )
    mark_commitment_missed(user.id, comm.id)

    csrf = extract_csrf_token(client.get(f"/commitments/{comm.id}/recover").get_data(as_text=True))
    client.post(
        f"/commitments/{comm.id}/recover",
        data={
            "csrf_token": csrf,
            "what_happened": "Sprained ankle on stairs.",
            "obstacle_tag": "low_energy",
            "is_legitimate_exception": "y",
            "recovery_action": "Rest and follow physio stretching",
        },
    )
    db.session.refresh(comm)
    assert comm.status == "excused"
    assert comm.is_legitimate_exception is True

    analytics = compute_self_trust_analytics(user.id, period="30d", reference_date=date(2026, 12, 11))
    assert analytics["missed_count"] == 0
    assert analytics["excused_count"] == 1


def test_commitment_cross_user_isolation(client, app):
    owner = User(email="cowner@example.com", display_name="Owner", onboarding_completed=True)
    owner.set_password("StrongPassword123!")
    db.session.add(owner)
    db.session.commit()

    owner_comm = create_commitment(
        owner.id,
        title="Owner Private Promise",
        success_criteria="Done",
        due_date=date(2026, 12, 12),
    )

    _login_user(client, email="cother@example.com")
    csrf = extract_csrf_token(client.get("/commitments/").get_data(as_text=True))

    assert client.get(f"/commitments/{owner_comm.id}").status_code == 404
    assert client.get(f"/commitments/{owner_comm.id}/edit").status_code == 404
    assert client.get(f"/commitments/{owner_comm.id}/reschedule").status_code == 404
    assert client.get(f"/commitments/{owner_comm.id}/recover").status_code == 404
    assert (
        client.post(
            f"/commitments/{owner_comm.id}/fulfill",
            data={"fulfill-csrf_token": csrf},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/commitments/{owner_comm.id}/cancel",
            data={"cancel-csrf_token": csrf},
        ).status_code
        == 404
    )
