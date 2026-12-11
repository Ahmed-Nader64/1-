"""Daily Task management service with ownership checks and non-destructive rescheduling."""

from __future__ import annotations

from datetime import date

from sqlalchemy import case, select
from sqlalchemy.orm import selectinload

from app.domain.constants import TASK_PRIORITIES, TASK_STATUSES
from app.extensions import db
from app.models.base import utc_now
from app.models.goal import Goal
from app.models.identity import Identity
from app.models.task import DailyTask
from app.utils.inputs import clean_text as _clean_text


class TaskServiceError(ValueError):
    """Raised when a task operation violates domain constraints."""


class TaskNotFoundError(LookupError):
    """Raised when a task or linked entity is missing for the user."""


def _validate_identity_and_goal(
    user_id: int,
    identity_id: int | None,
    goal_id: int | None,
) -> tuple[int | None, int | None]:
    resolved_identity: int | None = None
    if identity_id:
        identity = db.session.scalar(
            select(Identity).where(Identity.id == identity_id, Identity.user_id == user_id)
        )
        if identity is None:
            raise TaskNotFoundError("Selected identity was not found.")
        resolved_identity = identity.id

    resolved_goal: int | None = None
    if goal_id:
        goal = db.session.scalar(
            select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
        )
        if goal is None:
            raise TaskNotFoundError("Selected goal was not found.")
        resolved_goal = goal.id

    return resolved_identity, resolved_goal


def list_tasks(
    user_id: int,
    *,
    view: str = "today",
    reference_date: date,
    priority: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
) -> list[DailyTask]:
    """List user tasks filtered by execution window, priority, identity, or goal."""
    stmt = (
        select(DailyTask)
        .options(selectinload(DailyTask.identity), selectinload(DailyTask.goal))
        .where(DailyTask.user_id == user_id)
    )

    if view == "today":
        stmt = stmt.where(
            DailyTask.scheduled_date == reference_date,
            DailyTask.status != "cancelled",
        )
    elif view == "overdue":
        stmt = stmt.where(
            DailyTask.scheduled_date < reference_date,
            DailyTask.status.in_(("pending", "in_progress")),
        )
    elif view == "upcoming":
        stmt = stmt.where(
            DailyTask.scheduled_date > reference_date,
            DailyTask.status.in_(("pending", "in_progress")),
        )
    elif view == "completed":
        stmt = stmt.where(DailyTask.status == "completed")
    elif view == "all":
        pass

    if priority and priority in TASK_PRIORITIES:
        stmt = stmt.where(DailyTask.priority == priority)
    if identity_id:
        stmt = stmt.where(DailyTask.identity_id == identity_id)
    if goal_id:
        stmt = stmt.where(DailyTask.goal_id == goal_id)

    priority_rank = case(
        (DailyTask.priority == "high", 0),
        (DailyTask.priority == "medium", 1),
        else_=2,
    )
    status_rank = case(
        (DailyTask.status == "in_progress", 0),
        (DailyTask.status == "pending", 1),
        (DailyTask.status == "completed", 2),
        else_=3,
    )
    stmt = stmt.order_by(
        status_rank,
        priority_rank,
        DailyTask.scheduled_date.asc(),
        DailyTask.created_at.desc(),
    )
    return list(db.session.scalars(stmt).all())


def get_task_for_user(user_id: int, task_id: int) -> DailyTask:
    """Fetch a DailyTask strictly owned by user_id."""
    task = db.session.scalar(
        select(DailyTask).where(DailyTask.id == task_id, DailyTask.user_id == user_id)
    )
    if task is None:
        raise TaskNotFoundError("Task not found.")
    return task


def create_task(
    user_id: int,
    *,
    title: str,
    scheduled_date: date,
    priority: str = "medium",
    due_date: date | None = None,
    description: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
) -> DailyTask:
    """Create a daily execution task linked optionally to an Identity or Goal."""
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 2:
        raise TaskServiceError("Task title must be at least 2 characters.")
    if priority not in TASK_PRIORITIES:
        raise TaskServiceError("Invalid task priority.")

    resolved_identity, resolved_goal = _validate_identity_and_goal(
        user_id,
        identity_id,
        goal_id,
    )

    task = DailyTask(
        user_id=user_id,
        identity_id=resolved_identity,
        goal_id=resolved_goal,
        title=cleaned_title[:160],
        description=_clean_text(description),
        priority=priority,
        scheduled_date=scheduled_date,
        original_scheduled_date=scheduled_date,
        due_date=due_date,
        status="pending",
    )
    db.session.add(task)
    db.session.commit()
    return task


def update_task(
    user_id: int,
    task_id: int,
    *,
    title: str,
    description: str | None = None,
    priority: str = "medium",
    scheduled_date: date,
    due_date: date | None = None,
    status: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
) -> DailyTask:
    """Update a task's details, links, priority, or status."""
    task = get_task_for_user(user_id, task_id)
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 2:
        raise TaskServiceError("Task title must be at least 2 characters.")
    if priority not in TASK_PRIORITIES:
        raise TaskServiceError("Invalid task priority.")

    resolved_identity, resolved_goal = _validate_identity_and_goal(
        user_id,
        identity_id,
        goal_id,
    )

    if scheduled_date != task.scheduled_date:
        task.rescheduled_count += 1
        task.scheduled_date = scheduled_date

    task.title = cleaned_title[:160]
    task.description = _clean_text(description)
    task.priority = priority
    task.due_date = due_date
    task.identity_id = resolved_identity
    task.goal_id = resolved_goal

    if status and status in TASK_STATUSES:
        task.status = status
        if status == "completed" and task.completed_at is None:
            task.completed_at = utc_now()
        elif status != "completed":
            task.completed_at = None

    db.session.commit()
    return task


def toggle_task_completion(user_id: int, task_id: int) -> DailyTask:
    """Toggle a task between completed and pending."""
    task = get_task_for_user(user_id, task_id)
    if task.status == "completed":
        task.status = "pending"
        task.completed_at = None
    else:
        task.status = "completed"
        task.completed_at = utc_now()
    db.session.commit()
    return task


def reschedule_task(
    user_id: int,
    task_id: int,
    *,
    new_scheduled_date: date,
) -> DailyTask:
    """Reschedule an incomplete task while preserving its original scheduled date."""
    task = get_task_for_user(user_id, task_id)
    if task.status in ("completed", "cancelled"):
        raise TaskServiceError("Only incomplete tasks can be rescheduled.")

    if new_scheduled_date != task.scheduled_date:
        task.scheduled_date = new_scheduled_date
        task.rescheduled_count += 1
        db.session.commit()
    return task


def delete_task(user_id: int, task_id: int) -> None:
    """Delete a user-owned task."""
    task = get_task_for_user(user_id, task_id)
    db.session.delete(task)
    db.session.commit()
