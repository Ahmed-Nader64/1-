"""Integration tests for Daily Tasks CRUD, priorities, deadlines, rescheduling, and isolation."""

from __future__ import annotations

from datetime import date

from app.extensions import db
from app.models.goal import Goal
from app.models.identity import Identity
from app.models.task import DailyTask
from app.models.user import User
from app.services.task_service import TaskServiceError, create_task, reschedule_task
from tests.conftest import extract_csrf_token


def _login_user(client, *, email: str) -> User:
    user = User(email=email, display_name="TaskUser", onboarding_completed=True)
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.commit()

    csrf = extract_csrf_token(client.get("/login").get_data(as_text=True))
    client.post(
        "/login",
        data={"csrf_token": csrf, "email": email, "password": "StrongPassword123!"},
    )
    return user


def test_task_crud_goal_identity_link_and_reschedule(client, app):
    user = _login_user(client, email="tasks@example.com")
    identity = Identity(user_id=user.id, name="I am a dependable builder.")
    goal = Goal(user_id=user.id, identity=identity, title="Launch FORGE v1")
    db.session.add_all([identity, goal])
    db.session.commit()

    # Create task via /tasks/new
    page = client.get("/tasks/new")
    assert page.status_code == 200
    csrf = extract_csrf_token(page.get_data(as_text=True))

    create_resp = client.post(
        "/tasks/new",
        data={
            "csrf_token": csrf,
            "title": "Write daily tracking tests",
            "description": "Cover timezone rollover and task rescheduling.",
            "priority": "high",
            "scheduled_date": "2026-12-11",
            "due_date": "2026-12-14",
            "identity_id": str(identity.id),
            "goal_id": str(goal.id),
        },
        follow_redirects=True,
    )
    assert create_resp.status_code == 200
    task = db.session.query(DailyTask).one()
    assert task.priority == "high"
    assert task.identity_id == identity.id
    assert task.goal_id == goal.id
    assert task.original_scheduled_date == date(2026, 12, 11)

    # Reschedule incomplete task
    csrf = extract_csrf_token(client.get("/tasks/").get_data(as_text=True))
    resched_resp = client.post(
        f"/tasks/{task.id}/reschedule",
        data={
            "csrf_token": csrf,
            "scheduled_date": "2026-12-12",
        },
        follow_redirects=True,
    )
    assert resched_resp.status_code == 200
    db.session.refresh(task)
    assert task.scheduled_date == date(2026, 12, 12)
    assert task.original_scheduled_date == date(2026, 12, 11)
    assert task.rescheduled_count == 1

    # Toggle complete via Today API
    toggle_resp = client.post(
        f"/api/v1/today/tasks/{task.id}/toggle",
        json={"target_date": "2026-12-12"},
        headers={"X-CSRFToken": csrf},
    )
    assert toggle_resp.status_code == 200
    db.session.refresh(task)
    assert task.is_completed is True
    assert task.completed_at is not None

    # Completed task cannot be rescheduled
    try:
        reschedule_task(user.id, task.id, new_scheduled_date=date(2026, 12, 15))
        raise AssertionError("Expected TaskServiceError for completed task reschedule")
    except TaskServiceError:
        pass


def test_task_cross_user_isolation(client, app):
    owner = User(email="taskowner@example.com", display_name="Owner", onboarding_completed=True)
    owner.set_password("StrongPassword123!")
    db.session.add(owner)
    db.session.commit()

    owner_task = create_task(owner.id, title="Private Task", scheduled_date=date(2026, 12, 11))

    _login_user(client, email="taskother@example.com")
    csrf = extract_csrf_token(client.get("/tasks/").get_data(as_text=True))

    assert client.get(f"/tasks/{owner_task.id}/edit").status_code == 404
    assert client.post(f"/tasks/{owner_task.id}/toggle", data={"csrf_token": csrf}).status_code == 404
    assert (
        client.post(
            f"/tasks/{owner_task.id}/reschedule",
            data={"csrf_token": csrf, "scheduled_date": "2026-12-15"},
        ).status_code
        == 404
    )
    assert client.post(f"/tasks/{owner_task.id}/delete", data={"csrf_token": csrf}).status_code == 404
    assert (
        client.post(
            f"/api/v1/today/tasks/{owner_task.id}/toggle",
            json={},
            headers={"X-CSRFToken": csrf},
        ).status_code
        == 404
    )
