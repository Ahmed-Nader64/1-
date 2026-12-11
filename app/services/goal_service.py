"""Goal, Milestone, and Evidence-Based Skill Development services."""

from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.domain.constants import (
    FOCUS_WORK_TYPES,
    GOAL_HORIZONS,
    GOAL_PRIORITIES,
    GOAL_STATUSES,
    IDENTITY_CATEGORY_LABELS,
    SKILL_ASSESSMENT_LEVELS,
)
from app.extensions import db
from app.models.base import utc_now
from app.models.focus_session import FocusSession
from app.models.goal import Goal, GoalMilestone
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.knowledge import LearningRecord
from app.models.skill import Skill, SkillAssessment
from app.models.task import DailyTask
from app.utils.inputs import clean_text as _clean_text


class GoalServiceError(ValueError):
    """Raised when a goal, milestone, or skill input violates domain rules."""


class GoalNotFoundError(LookupError):
    """Raised when a goal, milestone, skill, or linked entity does not exist for the user."""


def _validate_identity(user_id: int, identity_id: int | None) -> int | None:
    if not identity_id:
        return None
    identity = db.session.scalar(
        select(Identity).where(Identity.id == int(identity_id), Identity.user_id == user_id)
    )
    if identity is None:
        raise GoalNotFoundError("Selected identity was not found.")
    return identity.id


def _resolve_owned_habits(user_id: int, habit_ids: list[int] | None) -> list[Habit]:
    if not habit_ids:
        return []
    unique_ids = list(dict.fromkeys(int(hid) for hid in habit_ids if hid))
    if not unique_ids:
        return []
    rows = list(
        db.session.scalars(
            select(Habit).where(Habit.user_id == user_id, Habit.id.in_(unique_ids))
        ).all()
    )
    if len(rows) != len(unique_ids):
        raise GoalNotFoundError("One or more selected habits were not found.")
    by_id = {r.id: r for r in rows}
    return [by_id[hid] for hid in unique_ids]


def _resolve_owned_skills(user_id: int, skill_ids: list[int] | None) -> list[Skill]:
    if not skill_ids:
        return []
    unique_ids = list(dict.fromkeys(int(sid) for sid in skill_ids if sid))
    if not unique_ids:
        return []
    rows = list(
        db.session.scalars(
            select(Skill).where(Skill.user_id == user_id, Skill.id.in_(unique_ids))
        ).all()
    )
    if len(rows) != len(unique_ids):
        raise GoalNotFoundError("One or more selected skills were not found.")
    by_id = {r.id: r for r in rows}
    return [by_id[sid] for sid in unique_ids]


def _validate_goal_attributes(
    *,
    title: str,
    horizon: str,
    priority: str,
    status: str,
    category: str,
    start_date: date | None,
    target_date: date | None,
) -> tuple[str, str, str, str, str]:
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 3:
        raise GoalServiceError("Goal title must be at least 3 characters.")

    cleaned_horizon = (horizon or "medium_term").strip()
    if cleaned_horizon not in GOAL_HORIZONS:
        raise GoalServiceError("Invalid goal horizon.")

    cleaned_priority = (priority or "medium").strip()
    if cleaned_priority not in GOAL_PRIORITIES:
        raise GoalServiceError("Invalid goal priority.")

    cleaned_status = (status or "active").strip()
    if cleaned_status not in GOAL_STATUSES:
        raise GoalServiceError("Invalid goal status.")

    cleaned_category = (category or "personal_growth").strip()
    if cleaned_category not in IDENTITY_CATEGORY_LABELS:
        raise GoalServiceError("Invalid goal category.")

    if start_date and target_date and target_date < start_date:
        raise GoalServiceError("Target date cannot be earlier than the start date.")

    return cleaned_title[:140], cleaned_horizon, cleaned_priority, cleaned_status, cleaned_category


def get_goal_for_user(user_id: int, goal_id: int) -> Goal:
    """Return a goal owned by user_id or raise GoalNotFoundError."""
    goal = db.session.scalar(
        select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
    )
    if goal is None:
        raise GoalNotFoundError("Goal was not found.")
    return goal


def list_goals(
    user_id: int,
    *,
    horizon: str | None = None,
    status: str | None = None,
    category: str | None = None,
    priority: str | None = None,
    identity_id: int | None = None,
) -> list[Goal]:
    """List user-owned goals filtered by horizon, status, category, priority, or identity."""
    stmt = (
        select(Goal)
        .options(
            selectinload(Goal.identity),
            selectinload(Goal.milestones),
            selectinload(Goal.habits),
            selectinload(Goal.skills),
        )
        .where(Goal.user_id == user_id)
    )
    if horizon in GOAL_HORIZONS:
        stmt = stmt.where(Goal.horizon == horizon)
    if status in GOAL_STATUSES:
        stmt = stmt.where(Goal.status == status)
    if category in IDENTITY_CATEGORY_LABELS:
        stmt = stmt.where(Goal.category == category)
    if priority in GOAL_PRIORITIES:
        stmt = stmt.where(Goal.priority == priority)
    if identity_id:
        stmt = stmt.where(Goal.identity_id == int(identity_id))

    stmt = stmt.order_by(Goal.target_date.asc().nulls_last(), Goal.id.desc())
    return list(db.session.scalars(stmt).all())


def create_goal(
    user_id: int,
    *,
    title: str,
    description: str | None = None,
    motivation: str | None = None,
    identity_id: int | None = None,
    category: str = "personal_growth",
    horizon: str = "medium_term",
    start_date: date | None = None,
    target_date: date | None = None,
    priority: str = "medium",
    status: str = "active",
    measurable_outcomes: str | None = None,
    habit_ids: list[int] | None = None,
    skill_ids: list[int] | None = None,
    initial_milestones: str | None = None,
) -> Goal:
    """Create a structured short-, medium-, or long-term goal with optional milestones and connections."""
    c_title, c_horizon, c_priority, c_status, c_category = _validate_goal_attributes(
        title=title,
        horizon=horizon,
        priority=priority,
        status=status,
        category=category,
        start_date=start_date,
        target_date=target_date,
    )
    resolved_identity = _validate_identity(user_id, identity_id)
    habits = _resolve_owned_habits(user_id, habit_ids)
    skills = _resolve_owned_skills(user_id, skill_ids)

    goal = Goal(
        user_id=user_id,
        identity_id=resolved_identity,
        title=c_title,
        description=_clean_text(description),
        why_it_matters=_clean_text(motivation),
        category=c_category,
        horizon=c_horizon,
        start_date=start_date,
        target_date=target_date,
        priority=c_priority,
        status=c_status,
        measurable_outcomes=_clean_text(measurable_outcomes),
        completed_at=utc_now() if c_status == "completed" else None,
        habits=habits,
        skills=skills,
    )
    db.session.add(goal)
    db.session.flush()

    if initial_milestones:
        lines = [line.strip() for line in initial_milestones.splitlines() if line.strip()]
        for idx, line in enumerate(lines, start=1):
            db.session.add(
                GoalMilestone(
                    goal_id=goal.id,
                    title=line[:160],
                    sort_order=idx,
                )
            )

    db.session.commit()
    return goal


def update_goal(
    user_id: int,
    goal_id: int,
    *,
    title: str,
    description: str | None = None,
    motivation: str | None = None,
    identity_id: int | None = None,
    category: str = "personal_growth",
    horizon: str = "medium_term",
    start_date: date | None = None,
    target_date: date | None = None,
    priority: str = "medium",
    status: str = "active",
    measurable_outcomes: str | None = None,
    habit_ids: list[int] | None = None,
    skill_ids: list[int] | None = None,
) -> Goal:
    """Update a user-owned goal without losing milestone or historical activity records."""
    goal = get_goal_for_user(user_id, goal_id)
    c_title, c_horizon, c_priority, c_status, c_category = _validate_goal_attributes(
        title=title,
        horizon=horizon,
        priority=priority,
        status=status,
        category=category,
        start_date=start_date,
        target_date=target_date,
    )
    resolved_identity = _validate_identity(user_id, identity_id)

    goal.title = c_title
    goal.description = _clean_text(description)
    goal.why_it_matters = _clean_text(motivation)
    goal.identity_id = resolved_identity
    goal.category = c_category
    goal.horizon = c_horizon
    goal.start_date = start_date
    goal.target_date = target_date
    goal.priority = c_priority
    goal.measurable_outcomes = _clean_text(measurable_outcomes)

    if c_status == "completed" and goal.status != "completed":
        goal.completed_at = utc_now()
    elif c_status != "completed":
        goal.completed_at = None
    goal.status = c_status

    if habit_ids is not None:
        goal.habits = _resolve_owned_habits(user_id, habit_ids)
    if skill_ids is not None:
        goal.skills = _resolve_owned_skills(user_id, skill_ids)

    db.session.commit()
    return goal


def change_goal_status(user_id: int, goal_id: int, *, status: str) -> Goal:
    """Transition a goal between active, paused, completed, and abandoned statuses."""
    cleaned_status = (status or "").strip()
    if cleaned_status not in GOAL_STATUSES:
        raise GoalServiceError("Invalid goal status.")
    goal = get_goal_for_user(user_id, goal_id)
    goal.status = cleaned_status
    goal.completed_at = utc_now() if cleaned_status == "completed" else None
    db.session.commit()
    return goal


def delete_goal(user_id: int, goal_id: int) -> None:
    """Delete a goal owned by the user (linked tasks/sessions keep SET NULL)."""
    goal = get_goal_for_user(user_id, goal_id)
    db.session.delete(goal)
    db.session.commit()


def _get_milestone_for_user(user_id: int, goal_id: int, milestone_id: int) -> tuple[Goal, GoalMilestone]:
    goal = get_goal_for_user(user_id, goal_id)
    milestone = db.session.scalar(
        select(GoalMilestone).where(
            GoalMilestone.id == milestone_id,
            GoalMilestone.goal_id == goal.id,
        )
    )
    if milestone is None:
        raise GoalNotFoundError("Milestone was not found.")
    return goal, milestone


def add_milestone(
    user_id: int,
    goal_id: int,
    *,
    title: str,
    description: str | None = None,
    target_date: date | None = None,
) -> GoalMilestone:
    """Append an ordered milestone to a user-owned goal."""
    goal = get_goal_for_user(user_id, goal_id)
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 2:
        raise GoalServiceError("Milestone title must be at least 2 characters.")

    max_order = max((m.sort_order for m in goal.milestones), default=0)
    milestone = GoalMilestone(
        goal_id=goal.id,
        title=cleaned_title[:160],
        description=_clean_text(description),
        target_date=target_date,
        sort_order=max_order + 1,
    )
    db.session.add(milestone)
    db.session.commit()
    return milestone


def toggle_milestone(
    user_id: int,
    goal_id: int,
    milestone_id: int,
    *,
    evidence_note: str | None = None,
) -> GoalMilestone:
    """Toggle a milestone between incomplete and completed with optional concrete evidence."""
    _, milestone = _get_milestone_for_user(user_id, goal_id, milestone_id)
    milestone.is_completed = not milestone.is_completed
    if milestone.is_completed:
        milestone.completed_at = utc_now()
        cleaned_ev = _clean_text(evidence_note)
        if cleaned_ev:
            milestone.evidence_note = cleaned_ev
    else:
        milestone.completed_at = None
        if evidence_note is not None:
            milestone.evidence_note = _clean_text(evidence_note)
    db.session.commit()
    return milestone


def reorder_milestone(
    user_id: int,
    goal_id: int,
    milestone_id: int,
    *,
    direction: str,
) -> list[GoalMilestone]:
    """Move a milestone up or down within its goal's ordered list."""
    if direction not in ("up", "down"):
        raise GoalServiceError("Reorder direction must be 'up' or 'down'.")
    goal, milestone = _get_milestone_for_user(user_id, goal_id, milestone_id)
    ordered = list(goal.milestones)
    for idx, item in enumerate(ordered, start=1):
        item.sort_order = idx

    pos = next((i for i, m in enumerate(ordered) if m.id == milestone.id), None)
    if pos is None:
        return ordered

    swap_idx = pos - 1 if direction == "up" else pos + 1
    if 0 <= swap_idx < len(ordered):
        ordered[pos].sort_order, ordered[swap_idx].sort_order = (
            ordered[swap_idx].sort_order,
            ordered[pos].sort_order,
        )
        db.session.commit()
    return list(
        db.session.scalars(
            select(GoalMilestone)
            .where(GoalMilestone.goal_id == goal.id)
            .order_by(GoalMilestone.sort_order.asc(), GoalMilestone.id.asc())
        ).all()
    )


def delete_milestone(user_id: int, goal_id: int, milestone_id: int) -> None:
    """Remove a milestone from a user-owned goal."""
    _, milestone = _get_milestone_for_user(user_id, goal_id, milestone_id)
    db.session.delete(milestone)
    db.session.commit()


def link_habit_to_goal(user_id: int, goal_id: int, habit_id: int) -> Goal:
    """Connect an existing user-owned habit to a goal."""
    goal = get_goal_for_user(user_id, goal_id)
    habit = _resolve_owned_habits(user_id, [habit_id])[0]
    if all(h.id != habit.id for h in goal.habits):
        goal.habits.append(habit)
        db.session.commit()
    return goal


def unlink_habit_from_goal(user_id: int, goal_id: int, habit_id: int) -> Goal:
    """Disconnect a habit from a goal without deleting either entity."""
    goal = get_goal_for_user(user_id, goal_id)
    goal.habits = [h for h in goal.habits if h.id != habit_id]
    db.session.commit()
    return goal


def link_skill_to_goal(user_id: int, goal_id: int, skill_id: int) -> Goal:
    """Connect an existing user-owned skill to a goal."""
    goal = get_goal_for_user(user_id, goal_id)
    skill = _resolve_owned_skills(user_id, [skill_id])[0]
    if all(s.id != skill.id for s in goal.skills):
        goal.skills.append(skill)
        db.session.commit()
    return goal


def unlink_skill_from_goal(user_id: int, goal_id: int, skill_id: int) -> Goal:
    """Disconnect a skill from a goal."""
    goal = get_goal_for_user(user_id, goal_id)
    goal.skills = [s for s in goal.skills if s.id != skill_id]
    db.session.commit()
    return goal


def get_goal_detail_context(user_id: int, goal_id: int) -> dict:
    """Assemble full goal workspace: milestones, connected habits, tasks, skills, focus, learning."""
    goal = get_goal_for_user(user_id, goal_id)

    tasks = list(
        db.session.scalars(
            select(DailyTask)
            .where(DailyTask.user_id == user_id, DailyTask.goal_id == goal.id)
            .order_by(DailyTask.scheduled_date.desc(), DailyTask.id.desc())
        ).all()
    )
    focus_sessions = list(
        db.session.scalars(
            select(FocusSession)
            .where(
                FocusSession.user_id == user_id,
                FocusSession.goal_id == goal.id,
                FocusSession.status != "in_progress",
            )
            .order_by(FocusSession.session_date.desc(), FocusSession.id.desc())
        ).all()
    )
    work_focus_minutes = sum(
        s.actual_minutes for s in focus_sessions if s.session_type in FOCUS_WORK_TYPES
    )
    learning_records = list(
        db.session.scalars(
            select(LearningRecord)
            .where(LearningRecord.user_id == user_id, LearningRecord.goal_id == goal.id)
            .order_by(LearningRecord.completion_date.desc(), LearningRecord.id.desc())
        ).all()
    )

    linked_habit_ids = {h.id for h in goal.habits}
    available_habits = [
        h
        for h in db.session.scalars(
            select(Habit)
            .where(Habit.user_id == user_id, Habit.status != "archived")
            .order_by(Habit.title.asc())
        ).all()
        if h.id not in linked_habit_ids
    ]

    linked_skill_ids = {s.id for s in goal.skills}
    available_skills = [
        s
        for s in db.session.scalars(
            select(Skill).where(Skill.user_id == user_id).order_by(Skill.name.asc())
        ).all()
        if s.id not in linked_skill_ids
    ]

    return {
        "goal": goal,
        "milestone_stats": goal.milestone_stats,
        "tasks": tasks,
        "focus_sessions": focus_sessions,
        "work_focus_minutes": work_focus_minutes,
        "learning_records": learning_records,
        "available_habits": available_habits,
        "available_skills": available_skills,
    }


def list_skills(user_id: int, *, category: str | None = None) -> list[Skill]:
    """List user-owned skills ordered alphabetically."""
    stmt = select(Skill).where(Skill.user_id == user_id)
    if category in IDENTITY_CATEGORY_LABELS:
        stmt = stmt.where(Skill.category == category)
    stmt = stmt.order_by(Skill.name.asc())
    return list(db.session.scalars(stmt).all())


def get_skill_for_user(user_id: int, skill_id: int) -> Skill:
    """Return a skill owned by user_id or raise GoalNotFoundError."""
    skill = db.session.scalar(
        select(Skill).where(Skill.id == skill_id, Skill.user_id == user_id)
    )
    if skill is None:
        raise GoalNotFoundError("Skill was not found.")
    return skill


def create_skill(
    user_id: int,
    *,
    name: str,
    category: str = "learning",
    description: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
) -> Skill:
    """Create a skill starting explicitly at 'not_assessed' until manual evidence is recorded."""
    cleaned_name = (name or "").strip()
    if len(cleaned_name) < 2:
        raise GoalServiceError("Skill name must be at least 2 characters.")
    cleaned_cat = (category or "learning").strip()
    if cleaned_cat not in IDENTITY_CATEGORY_LABELS:
        raise GoalServiceError("Invalid skill category.")

    dup = db.session.scalar(
        select(Skill).where(
            Skill.user_id == user_id,
            func.lower(Skill.name) == cleaned_name.lower(),
        )
    )
    if dup is not None:
        raise GoalServiceError(f"You already track a skill named '{dup.name}'.")

    resolved_identity = _validate_identity(user_id, identity_id)
    linked_goal = get_goal_for_user(user_id, int(goal_id)) if goal_id else None

    skill = Skill(
        user_id=user_id,
        identity_id=resolved_identity,
        name=cleaned_name[:100],
        category=cleaned_cat,
        description=_clean_text(description),
        current_level="not_assessed",
        last_assessed_at=None,
    )
    db.session.add(skill)
    db.session.flush()

    if linked_goal is not None:
        linked_goal.skills.append(skill)

    db.session.commit()
    return skill


def record_skill_assessment(
    user_id: int,
    skill_id: int,
    *,
    assessed_level: str,
    evidence_summary: str,
    assessed_date: date,
    goal_id: int | None = None,
    learning_record_id: int | None = None,
    strengths_note: str | None = None,
    next_gap_note: str | None = None,
) -> SkillAssessment:
    """Record a manual, evidence-backed skill assessment without inferring mastery from activity volume."""
    skill = get_skill_for_user(user_id, skill_id)

    cleaned_level = (assessed_level or "").strip()
    if cleaned_level not in SKILL_ASSESSMENT_LEVELS:
        raise GoalServiceError("Choose a valid proficiency level backed by concrete evidence.")

    cleaned_evidence = _clean_text(evidence_summary) or ""
    if len(cleaned_evidence) < 10:
        raise GoalServiceError(
            "Provide concrete evidence (at least 10 characters) explaining how you demonstrated this level."
        )

    res_goal = None
    if goal_id:
        res_goal = get_goal_for_user(user_id, int(goal_id)).id

    res_learning = None
    if learning_record_id:
        lr = db.session.scalar(
            select(LearningRecord).where(
                LearningRecord.id == int(learning_record_id),
                LearningRecord.user_id == user_id,
            )
        )
        if lr is None:
            raise GoalNotFoundError("Selected learning record was not found.")
        res_learning = lr.id

    assessment = SkillAssessment(
        user_id=user_id,
        skill_id=skill.id,
        goal_id=res_goal,
        learning_record_id=res_learning,
        assessed_date=assessed_date,
        previous_level=skill.current_level,
        assessed_level=cleaned_level,
        evidence_summary=cleaned_evidence,
        strengths_note=_clean_text(strengths_note),
        next_gap_note=_clean_text(next_gap_note),
    )
    db.session.add(assessment)

    skill.current_level = cleaned_level
    skill.last_assessed_at = datetime.combine(
        assessed_date, datetime.min.time(), tzinfo=timezone.utc
    )
    db.session.commit()
    return assessment


def get_skill_detail_context(user_id: int, skill_id: int) -> dict:
    """Gather assessments, connected goals, learning records, and supporting focus context for a skill."""
    skill = get_skill_for_user(user_id, skill_id)
    connected_goals = list(skill.goals)
    goal_ids = [g.id for g in connected_goals]

    all_records = list(
        db.session.scalars(
            select(LearningRecord)
            .where(LearningRecord.user_id == user_id)
            .order_by(LearningRecord.completion_date.desc(), LearningRecord.id.desc())
        ).all()
    )
    assessment_lr_ids = {a.learning_record_id for a in skill.assessments if a.learning_record_id}
    skill_lower = skill.name.lower()
    matching_learning_records = [
        r
        for r in all_records
        if r.id in assessment_lr_ids
        or any(tag.lower() == skill_lower for tag in r.skill_list)
        or (r.goal_id and r.goal_id in goal_ids)
    ]

    supporting_focus_minutes = 0
    if goal_ids:
        sessions = list(
            db.session.scalars(
                select(FocusSession).where(
                    FocusSession.user_id == user_id,
                    FocusSession.goal_id.in_(goal_ids),
                    FocusSession.status != "in_progress",
                )
            ).all()
        )
        supporting_focus_minutes = sum(
            s.actual_minutes for s in sessions if s.session_type in FOCUS_WORK_TYPES
        )

    return {
        "skill": skill,
        "assessments": list(skill.assessments),
        "connected_goals": connected_goals,
        "matching_learning_records": matching_learning_records,
        "all_learning_records": all_records,
        "supporting_focus_minutes": supporting_focus_minutes,
    }
