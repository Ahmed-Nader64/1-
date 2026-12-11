"""Lightweight Personal Knowledge Management service with connected activity insights."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.domain.constants import FOCUS_WORK_TYPES
from app.extensions import db
from app.models.focus_session import FocusSession
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.knowledge import LearningRecord
from app.utils.inputs import clean_text as _clean_text


class KnowledgeServiceError(ValueError):
    """Raised when a learning record violates domain validation rules."""


class KnowledgeNotFoundError(LookupError):
    """Raised when a learning record or linked entity does not exist for the user."""


def _normalize_skills(raw: str | None) -> str | None:
    if not raw:
        return None
    seen: set[str] = set()
    cleaned: list[str] = []
    for part in raw.split(","):
        skill = part.strip()
        if not skill:
            continue
        key = skill.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(skill)
    if not cleaned:
        return None
    joined = ", ".join(cleaned)
    return joined[:300]


def _resolve_owned_links(
    user_id: int,
    *,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    focus_session_id: int | None = None,
) -> tuple[int | None, int | None, int | None, int | None]:
    res_identity = None
    if identity_id:
        row = db.session.scalar(
            select(Identity).where(Identity.id == int(identity_id), Identity.user_id == user_id)
        )
        if row is None:
            raise KnowledgeNotFoundError("Selected identity was not found.")
        res_identity = row.id

    res_goal = None
    if goal_id:
        row = db.session.scalar(
            select(Goal).where(Goal.id == int(goal_id), Goal.user_id == user_id)
        )
        if row is None:
            raise KnowledgeNotFoundError("Selected goal was not found.")
        res_goal = row.id

    res_habit = None
    if habit_id:
        row = db.session.scalar(
            select(Habit).where(Habit.id == int(habit_id), Habit.user_id == user_id)
        )
        if row is None:
            raise KnowledgeNotFoundError("Selected habit was not found.")
        res_habit = row.id

    res_focus = None
    if focus_session_id:
        row = db.session.scalar(
            select(FocusSession).where(
                FocusSession.id == int(focus_session_id),
                FocusSession.user_id == user_id,
            )
        )
        if row is None:
            raise KnowledgeNotFoundError("Selected focus session was not found.")
        res_focus = row.id

    return res_identity, res_goal, res_habit, res_focus


def create_learning_record(
    user_id: int,
    *,
    subject: str,
    topic: str,
    completion_date: date,
    learning_source: str | None = None,
    notes: str | None = None,
    key_takeaways: str | None = None,
    questions: str | None = None,
    practical_applications: str | None = None,
    related_skills: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    focus_session_id: int | None = None,
) -> LearningRecord:
    """Create and persist a learning record owned by the user."""
    cleaned_subject = _clean_text(subject)
    cleaned_topic = _clean_text(topic)
    if not cleaned_subject:
        raise KnowledgeServiceError("Subject is required.")
    if not cleaned_topic:
        raise KnowledgeServiceError("Topic is required.")

    res_identity, res_goal, res_habit, res_focus = _resolve_owned_links(
        user_id,
        identity_id=identity_id,
        goal_id=goal_id,
        habit_id=habit_id,
        focus_session_id=focus_session_id,
    )

    record = LearningRecord(
        user_id=user_id,
        identity_id=res_identity,
        goal_id=res_goal,
        habit_id=res_habit,
        focus_session_id=res_focus,
        subject=cleaned_subject[:120],
        topic=cleaned_topic[:200],
        learning_source=(_clean_text(learning_source) or "")[:255] or None,
        notes=_clean_text(notes),
        key_takeaways=_clean_text(key_takeaways),
        questions=_clean_text(questions),
        practical_applications=_clean_text(practical_applications),
        related_skills=_normalize_skills(related_skills),
        completion_date=completion_date,
    )
    db.session.add(record)
    db.session.commit()
    return record


def get_learning_record_for_user(user_id: int, record_id: int) -> LearningRecord:
    """Return a single learning record owned by user_id or raise KnowledgeNotFoundError."""
    record = db.session.scalar(
        select(LearningRecord).where(
            LearningRecord.id == record_id,
            LearningRecord.user_id == user_id,
        )
    )
    if record is None:
        raise KnowledgeNotFoundError("Learning record was not found.")
    return record


def list_learning_records(
    user_id: int,
    *,
    subject: str | None = None,
    skill: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    query: str | None = None,
    limit: int = 100,
) -> list[LearningRecord]:
    """List a user's learning records with optional subject, skill, link, or keyword filters."""
    stmt = (
        select(LearningRecord)
        .options(
            selectinload(LearningRecord.identity),
            selectinload(LearningRecord.goal),
            selectinload(LearningRecord.habit),
            selectinload(LearningRecord.focus_session),
        )
        .where(LearningRecord.user_id == user_id)
    )

    cleaned_subject = _clean_text(subject)
    if cleaned_subject:
        stmt = stmt.where(LearningRecord.subject == cleaned_subject)
    if identity_id:
        stmt = stmt.where(LearningRecord.identity_id == int(identity_id))
    if goal_id:
        stmt = stmt.where(LearningRecord.goal_id == int(goal_id))
    if habit_id:
        stmt = stmt.where(LearningRecord.habit_id == int(habit_id))

    stmt = stmt.order_by(LearningRecord.completion_date.desc(), LearningRecord.id.desc())
    rows = list(db.session.scalars(stmt).all())

    cleaned_skill = _clean_text(skill)
    if cleaned_skill:
        skill_lower = cleaned_skill.lower()
        rows = [r for r in rows if any(s.lower() == skill_lower for s in r.skill_list)]

    cleaned_query = _clean_text(query)
    if cleaned_query:
        q_lower = cleaned_query.lower()
        filtered: list[LearningRecord] = []
        for r in rows:
            haystack = " ".join(
                filter(
                    None,
                    [
                        r.subject,
                        r.topic,
                        r.learning_source,
                        r.notes,
                        r.key_takeaways,
                        r.questions,
                        r.practical_applications,
                        r.related_skills,
                    ],
                )
            ).lower()
            if q_lower in haystack:
                filtered.append(r)
        rows = filtered

    return rows[:limit]


def update_learning_record(
    user_id: int,
    record_id: int,
    *,
    subject: str,
    topic: str,
    completion_date: date,
    learning_source: str | None = None,
    notes: str | None = None,
    key_takeaways: str | None = None,
    questions: str | None = None,
    practical_applications: str | None = None,
    related_skills: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    focus_session_id: int | None = None,
) -> LearningRecord:
    """Update an existing learning record owned by the user."""
    record = get_learning_record_for_user(user_id, record_id)

    cleaned_subject = _clean_text(subject)
    cleaned_topic = _clean_text(topic)
    if not cleaned_subject:
        raise KnowledgeServiceError("Subject is required.")
    if not cleaned_topic:
        raise KnowledgeServiceError("Topic is required.")

    res_identity, res_goal, res_habit, res_focus = _resolve_owned_links(
        user_id,
        identity_id=identity_id,
        goal_id=goal_id,
        habit_id=habit_id,
        focus_session_id=focus_session_id,
    )

    record.subject = cleaned_subject[:120]
    record.topic = cleaned_topic[:200]
    record.completion_date = completion_date
    record.learning_source = (_clean_text(learning_source) or "")[:255] or None
    record.notes = _clean_text(notes)
    record.key_takeaways = _clean_text(key_takeaways)
    record.questions = _clean_text(questions)
    record.practical_applications = _clean_text(practical_applications)
    record.related_skills = _normalize_skills(related_skills)
    record.identity_id = res_identity
    record.goal_id = res_goal
    record.habit_id = res_habit
    record.focus_session_id = res_focus

    db.session.commit()
    return record


def delete_learning_record(user_id: int, record_id: int) -> None:
    """Delete a learning record owned by user_id."""
    record = get_learning_record_for_user(user_id, record_id)
    db.session.delete(record)
    db.session.commit()


def get_learning_activity_summary(user_id: int, *, today_date: date) -> dict:
    """Compute real learning activity metrics across records, subjects, skills, and linked focus."""
    records = list(
        db.session.scalars(
            select(LearningRecord).where(LearningRecord.user_id == user_id)
        ).all()
    )
    subjects = sorted({r.subject for r in records if r.subject})
    skill_counts: Counter[str] = Counter()
    skill_display: dict[str, str] = {}
    for r in records:
        for skill in r.skill_list:
            key = skill.lower()
            skill_counts[key] += 1
            skill_display.setdefault(key, skill)

    top_skills = [
        {"name": skill_display[k], "count": cnt}
        for k, cnt in skill_counts.most_common(10)
    ]

    week_cutoff = today_date - timedelta(days=6)
    recent_count = sum(1 for r in records if week_cutoff <= r.completion_date <= today_date)

    linked_focus_ids = {r.focus_session_id for r in records if r.focus_session_id}
    focused_minutes = 0
    if linked_focus_ids:
        sessions = list(
            db.session.scalars(
                select(FocusSession).where(
                    FocusSession.user_id == user_id,
                    FocusSession.id.in_(linked_focus_ids),
                    FocusSession.status != "in_progress",
                )
            ).all()
        )
        focused_minutes = sum(
            s.actual_minutes for s in sessions if s.session_type in FOCUS_WORK_TYPES
        )

    return {
        "total_records": len(records),
        "recent_7d_count": recent_count,
        "subjects": subjects,
        "subject_count": len(subjects),
        "skill_count": len(skill_display),
        "top_skills": top_skills,
        "focused_learning_minutes": focused_minutes,
    }
