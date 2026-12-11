"""Daily Tracking & Execution Engine: timezone-aware schedule evaluation and Today dashboard."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.domain.constants import EVALUATED_HABIT_STATE_LABELS, FOCUS_WORK_TYPES
from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.focus_session import FocusSession
from app.models.goal import Goal, GoalMilestone
from app.models.habit import Habit, HabitLog, HabitSchedule
from app.models.mastery_evidence import MasteryEvidence
from app.models.psychology import DailyReflection, DiscomfortChallenge, SelfEfficacyRecord
from app.models.task import DailyTask
from app.models.user import User
from app.services.focus_service import get_active_focus_session
from app.services.identity_service import (
    get_identity_summary_stats,
    list_identities,
    list_recent_evidence_for_user,
)
from app.services.onboarding_service import get_or_create_profile
from app.services.task_service import list_tasks
from app.services.timezone_service import local_now, to_local_datetime


def get_effective_schedule_for_date(habit: Habit, target_date: date) -> HabitSchedule | None:
    """Return the HabitSchedule effective on target_date (respecting past reschedules)."""
    candidates = [
        sched
        for sched in habit.schedules
        if sched.effective_from <= target_date
        and (sched.effective_to is None or sched.effective_to >= target_date)
    ]
    if candidates:
        candidates.sort(key=lambda s: (s.effective_from, s.id), reverse=True)
        return candidates[0]

    # Fallback if schedules were created later than target_date
    earlier = [sched for sched in habit.schedules if sched.effective_from <= target_date]
    if earlier:
        earlier.sort(key=lambda s: (s.effective_from, s.id), reverse=True)
        return earlier[0]
    return None


def is_habit_scheduled_on_date(
    habit: Habit,
    schedule: HabitSchedule | None,
    target_date: date,
) -> bool:
    """Determine whether a habit is scheduled on target_date based on its effective schedule."""
    if target_date < habit.start_date:
        return False

    if habit.status in ("paused", "archived", "graduated"):
        return False

    if schedule is None:
        return habit.schedule_type == "daily"

    if schedule.schedule_type == "daily":
        return True

    if schedule.schedule_type == "specific_weekdays":
        weekday_bit = 1 << target_date.weekday()  # Mon=1 .. Sun=64
        return bool(schedule.weekdays_mask and (schedule.weekdays_mask & weekday_bit))

    if schedule.schedule_type == "interval_days":
        interval = schedule.interval_days or 1
        delta_days = (target_date - schedule.effective_from).days
        return delta_days >= 0 and (delta_days % interval == 0)

    if schedule.schedule_type == "times_per_week":
        # Flexible weekly habits are eligible on any day of the week until their weekly target is reached
        return True

    return False


def _week_bounds(target_date: date) -> tuple[date, date]:
    """Return Monday..Sunday ISO week boundaries containing target_date."""
    week_start = target_date - timedelta(days=target_date.weekday())
    week_end = week_start + timedelta(days=6)
    return week_start, week_end


def evaluate_habit_for_date(
    habit: Habit,
    *,
    target_date: date,
    user_tz: str,
    log: HabitLog | None,
    week_show_ups: int = 0,
    now_utc: datetime | None = None,
) -> dict:
    """Evaluate a habit into one of the explicit behavioral states for target_date.

    States:
    - not_scheduled
    - not_yet_due
    - in_progress
    - partially_completed (or minimum_version / skipped_intentionally)
    - completed
    - missed (ONLY after the scheduled completion window has ended)
    """
    user_local_now = local_now(user_tz, now_utc=now_utc)
    today_local = user_local_now.date()

    schedule = get_effective_schedule_for_date(habit, target_date)
    scheduled = is_habit_scheduled_on_date(habit, schedule, target_date)

    weekly_target = (
        schedule.times_per_week
        if schedule and schedule.schedule_type == "times_per_week"
        else None
    )

    if log is not None:
        state = log.status
        is_scheduled_effective = scheduled or True
    elif not scheduled:
        state = "not_scheduled"
        is_scheduled_effective = False
    elif weekly_target is not None and week_show_ups >= weekly_target:
        # Flexible weekly target already satisfied for this week
        state = "not_scheduled"
        is_scheduled_effective = False
    elif target_date > today_local:
        state = "not_yet_due"
        is_scheduled_effective = True
    elif target_date == today_local:
        if (
            schedule is not None
            and schedule.preferred_time is not None
            and user_local_now.time() < schedule.preferred_time
        ):
            state = "not_yet_due"
        else:
            state = "in_progress"
        is_scheduled_effective = True
    else:
        # Past date with no log
        if weekly_target is not None:
            _, week_end = _week_bounds(target_date)
            if week_end >= today_local:
                # Flexible week window is still open; never mark past days in open week as missed
                state = "not_scheduled"
                is_scheduled_effective = False
            else:
                state = "missed"
                is_scheduled_effective = True
        else:
            state = "missed"
            is_scheduled_effective = True

    effective_target_val = (
        log.target_snapshot_value if log is not None else habit.target_value
    )
    effective_target_unit = (
        log.target_snapshot_unit if log is not None else habit.target_unit
    )
    progress_pct: int | None = None
    if effective_target_val and log is not None and log.achieved_value is not None:
        progress_pct = min(100, max(0, round((log.achieved_value / effective_target_val) * 100)))
    elif state == "completed":
        progress_pct = 100

    completed_at_local = to_local_datetime(log.completed_at, user_tz) if log else None

    return {
        "habit": habit,
        "schedule": schedule,
        "schedule_summary": schedule.summary if schedule else habit.schedule_summary,
        "preferred_time": schedule.preferred_time if schedule else None,
        "is_scheduled": is_scheduled_effective,
        "state": state,
        "state_label": EVALUATED_HABIT_STATE_LABELS.get(state, state),
        "log": log,
        "completed_at_local": completed_at_local,
        "progress_pct": progress_pct,
        "effective_target_value": effective_target_val,
        "effective_target_unit": effective_target_unit,
        "weekly_target": weekly_target,
        "week_show_ups": week_show_ups,
    }


def build_daily_dashboard_context(
    user: User,
    *,
    target_date: date | None = None,
    now_utc: datetime | None = None,
) -> dict:
    """Assemble the complete Today Execution Dashboard payload for a user and local date."""
    user_local_now = local_now(user.timezone, now_utc=now_utc)
    today_local = user_local_now.date()
    resolved_date = target_date or today_local

    # Load all non-deleted user habits (active plus any that have a log on resolved_date)
    all_habits = list(
        db.session.scalars(
            select(Habit)
            .options(selectinload(Habit.schedules), selectinload(Habit.identity))
            .where(Habit.user_id == user.id)
            .order_by(Habit.created_at.asc(), Habit.id.asc())
        ).all()
    )

    week_start, week_end = _week_bounds(resolved_date)
    logs_in_week = list(
        db.session.scalars(
            select(HabitLog).where(
                HabitLog.user_id == user.id,
                HabitLog.log_date >= week_start,
                HabitLog.log_date <= week_end,
            )
        ).all()
    )

    log_on_date_by_habit: dict[int, HabitLog] = {}
    week_show_ups_by_habit: dict[int, int] = {}
    for entry in logs_in_week:
        if entry.log_date == resolved_date:
            log_on_date_by_habit[entry.habit_id] = entry
        if entry.status in ("completed", "minimum_version"):
            week_show_ups_by_habit[entry.habit_id] = (
                week_show_ups_by_habit.get(entry.habit_id, 0) + 1
            )

    evaluated_scheduled: list[dict] = []
    evaluated_unscheduled: list[dict] = []

    for habit in all_habits:
        log = log_on_date_by_habit.get(habit.id)
        if habit.status in ("paused", "archived", "graduated") and log is None:
            continue
        item = evaluate_habit_for_date(
            habit,
            target_date=resolved_date,
            user_tz=user.timezone,
            log=log,
            week_show_ups=week_show_ups_by_habit.get(habit.id, 0),
            now_utc=now_utc,
        )
        if item["is_scheduled"]:
            evaluated_scheduled.append(item)
        elif habit.status == "active":
            evaluated_unscheduled.append(item)

    evaluated_scheduled.sort(
        key=lambda row: (
            row["preferred_time"] is None,
            row["preferred_time"] or datetime.min.time(),
            row["habit"].title.lower(),
        )
    )

    # Tasks for selected date + overdue incomplete tasks
    today_tasks = list_tasks(
        user.id,
        view="today",
        reference_date=resolved_date,
    )
    overdue_tasks = (
        list_tasks(user.id, view="overdue", reference_date=today_local)
        if resolved_date == today_local
        else []
    )

    # Summary counts (neutral progress indicators)
    completed_count = sum(1 for r in evaluated_scheduled if r["state"] == "completed")
    minimum_count = sum(1 for r in evaluated_scheduled if r["state"] == "minimum_version")
    partial_count = sum(1 for r in evaluated_scheduled if r["state"] == "partially_completed")
    in_progress_count = sum(1 for r in evaluated_scheduled if r["state"] == "in_progress")
    not_yet_due_count = sum(1 for r in evaluated_scheduled if r["state"] == "not_yet_due")
    skipped_count = sum(1 for r in evaluated_scheduled if r["state"] == "skipped_intentionally")
    missed_count = sum(1 for r in evaluated_scheduled if r["state"] == "missed")

    scheduled_total = len(evaluated_scheduled)
    effective_denominator = max(0, scheduled_total - skipped_count)
    show_ups = completed_count + minimum_count
    show_up_pct = (
        round((show_ups / effective_denominator) * 100)
        if effective_denominator > 0
        else 0
    )

    tasks_total = len(today_tasks)
    tasks_completed = sum(1 for t in today_tasks if t.status == "completed")

    summary = {
        "scheduled_total": scheduled_total,
        "completed": completed_count,
        "minimum_version": minimum_count,
        "partially_completed": partial_count,
        "in_progress": in_progress_count,
        "not_yet_due": not_yet_due_count,
        "skipped": skipped_count,
        "missed": missed_count,
        "show_ups": show_ups,
        "show_up_pct": show_up_pct,
        "tasks_total": tasks_total,
        "tasks_completed": tasks_completed,
    }

    # Upcoming Commitments (next 14 days from local today)
    upcoming_window_end = today_local + timedelta(days=14)
    upcoming_commitments = list(
        db.session.scalars(
            select(PersonalCommitment)
            .where(
                PersonalCommitment.user_id == user.id,
                PersonalCommitment.status == "active",
                PersonalCommitment.due_date <= upcoming_window_end,
            )
            .order_by(PersonalCommitment.due_date.asc(), PersonalCommitment.id.asc())
            .limit(5)
        ).all()
    )

    # Recent activity feed (unified habit logs, completed tasks, mastery evidence)
    recent_activity = _build_recent_activity(user)

    # Supporting context
    active_identities = list_identities(user.id, view="active")
    identity_stats = {
        identity.id: get_identity_summary_stats(identity, reference_date=today_local)
        for identity in active_identities
    }
    active_goals = list(
        db.session.scalars(
            select(Goal)
            .options(selectinload(Goal.milestones), selectinload(Goal.identity))
            .where(Goal.user_id == user.id, Goal.status == "active")
            .order_by(Goal.target_date.asc().nulls_last(), Goal.title.asc())
        ).all()
    )
    onboarding_profile = get_or_create_profile(user.id)
    recent_evidence = list_recent_evidence_for_user(user.id, limit=4)
    today_reflection = db.session.scalar(
        select(DailyReflection).where(
            DailyReflection.user_id == user.id,
            DailyReflection.reflection_date == resolved_date,
        )
    )
    today_challenges = list(
        db.session.scalars(
            select(DiscomfortChallenge)
            .where(
                DiscomfortChallenge.user_id == user.id,
                DiscomfortChallenge.planned_date == resolved_date,
            )
            .order_by(DiscomfortChallenge.id.asc())
        ).all()
    )

    featured_identity = (
        active_identities[resolved_date.toordinal() % len(active_identities)]
        if active_identities
        else None
    )
    habit_groups = _group_habits_by_time(evaluated_scheduled)
    habit_strips = _build_habit_strips(all_habits, user.id, resolved_date, days=14)
    focus_today = _build_focus_today(user, resolved_date)
    goal_tracks = _build_goal_tracks(active_goals, limit=4)
    recent_achievements = _build_recent_achievements(user, limit=6)

    return {
        "local_today": today_local,
        "local_now": user_local_now,
        "greeting_text": _greeting_for_hour(user_local_now.hour),
        "target_date": resolved_date,
        "prev_date": resolved_date - timedelta(days=1),
        "next_date": resolved_date + timedelta(days=1),
        "is_today": resolved_date == today_local,
        "is_past": resolved_date < today_local,
        "is_future": resolved_date > today_local,
        "scheduled_habits": evaluated_scheduled,
        "unscheduled_habits": evaluated_unscheduled,
        "habit_groups": habit_groups,
        "habit_strips": habit_strips,
        "summary": summary,
        "today_tasks": today_tasks,
        "overdue_tasks": overdue_tasks,
        "upcoming_commitments": upcoming_commitments,
        "recent_activity": recent_activity,
        "active_identities": active_identities,
        "featured_identity": featured_identity,
        "identity_stats": identity_stats,
        "active_goals": active_goals,
        "goal_tracks": goal_tracks,
        "focus_today": focus_today,
        "recent_achievements": recent_achievements,
        "onboarding_profile": onboarding_profile,
        "recent_evidence": recent_evidence,
        "today_reflection": today_reflection,
        "today_challenges": today_challenges,
    }


def _greeting_for_hour(hour: int) -> str:
    """Return a grounded time-of-day greeting for the local clock hour."""
    if 5 <= hour < 12:
        return "Good morning"
    if 12 <= hour < 17:
        return "Good afternoon"
    if 17 <= hour < 22:
        return "Good evening"
    return "Good night"


def _time_bucket_for_time(preferred_time) -> str:
    """Map a habit's preferred_time into Morning, Afternoon, Evening, or Anytime."""
    if preferred_time is None:
        return "Anytime"
    if preferred_time.hour < 12:
        return "Morning"
    if preferred_time.hour < 17:
        return "Afternoon"
    return "Evening"


def _group_habits_by_time(evaluated_habits: list[dict]) -> list[dict]:
    """Group scheduled habits by time-of-day window while keeping deterministic order."""
    order = ("Morning", "Afternoon", "Evening", "Anytime")
    buckets: dict[str, list[dict]] = {name: [] for name in order}
    for item in evaluated_habits:
        bucket = _time_bucket_for_time(item.get("preferred_time"))
        buckets[bucket].append(item)
    return [{"label": name, "habits": buckets[name]} for name in order if buckets[name]]


def _build_habit_strips(
    habits: list[Habit],
    user_id: int,
    end_date: date,
    *,
    days: int = 14,
) -> dict[int, list[dict]]:
    """Build batched 14-day heat level strips (-1 unscheduled, 0..4 intensity) per habit."""
    if not habits:
        return {}

    start_date = end_date - timedelta(days=days - 1)
    logs = list(
        db.session.scalars(
            select(HabitLog).where(
                HabitLog.user_id == user_id,
                HabitLog.log_date >= start_date,
                HabitLog.log_date <= end_date,
            )
        ).all()
    )
    log_map = {(entry.habit_id, entry.log_date): entry for entry in logs}
    heat_by_status = {
        "completed": 4,
        "minimum_version": 3,
        "partially_completed": 2,
        "skipped_intentionally": 1,
        "missed": 0,
    }

    strips: dict[int, list[dict]] = {}
    for habit in habits:
        row: list[dict] = []
        for offset in range(days):
            day = start_date + timedelta(days=offset)
            entry = log_map.get((habit.id, day))
            if entry is not None:
                heat = heat_by_status.get(entry.status, 1)
                status_label = EVALUATED_HABIT_STATE_LABELS.get(entry.status, entry.status)
            else:
                schedule = get_effective_schedule_for_date(habit, day)
                if is_habit_scheduled_on_date(habit, schedule, day):
                    heat = 0
                    status_label = "No log"
                else:
                    heat = -1
                    status_label = "Not scheduled"
            row.append(
                {
                    "date": day.isoformat(),
                    "heat": heat,
                    "label": f"{day.strftime('%b %d')}: {status_label}",
                }
            )
        strips[habit.id] = row
    return strips


def _build_focus_today(user: User, target_date: date) -> dict:
    """Summarize focus time and 24-hour timeline blocks for target_date."""
    rows = list(
        db.session.scalars(
            select(FocusSession)
            .where(
                FocusSession.user_id == user.id,
                FocusSession.session_date == target_date,
            )
            .order_by(FocusSession.started_at.asc(), FocusSession.id.asc())
        ).all()
    )
    blocks: list[dict] = []
    work_minutes = 0
    work_sessions = 0
    interruptions = 0

    for sess in rows:
        local_start = to_local_datetime(sess.started_at, user.timezone)
        start_minute = local_start.hour * 60 + local_start.minute
        is_work = sess.session_type in FOCUS_WORK_TYPES
        if sess.status != "in_progress" and is_work:
            work_minutes += sess.actual_minutes
            interruptions += sess.interruption_count
            if sess.status in ("completed", "interrupted"):
                work_sessions += 1

        duration_mins = (
            sess.planned_minutes
            if sess.status == "in_progress"
            else max(1, sess.actual_minutes)
        )
        start_pct = round((start_minute / 1440.0) * 100.0, 2)
        width_pct = round(min(100.0 - start_pct, max(1.5, (duration_mins / 1440.0) * 100.0)), 2)
        blocks.append(
            {
                "id": sess.id,
                "is_work": is_work,
                "status": sess.status,
                "actual_minutes": sess.actual_minutes,
                "planned_minutes": sess.planned_minutes,
                "intention_note": sess.intention_note or "",
                "start_label": local_start.strftime("%H:%M"),
                "start_pct": start_pct,
                "width_pct": width_pct,
            }
        )

    active_session = get_active_focus_session(user.id)
    return {
        "work_minutes_today": work_minutes,
        "work_sessions_today": work_sessions,
        "interruptions_today": interruptions,
        "blocks": blocks,
        "active_session": active_session,
    }


def _build_goal_tracks(active_goals: list[Goal], *, limit: int = 4) -> list[dict]:
    """Assemble goal progress with ordered milestone nodes for horizontal track display."""
    tracks: list[dict] = []
    for goal in active_goals[:limit]:
        ordered = sorted(goal.milestones, key=lambda m: (m.sort_order, m.id))
        current_assigned = False
        nodes: list[dict] = []
        for ms in ordered:
            is_current = False
            if not ms.is_completed and not current_assigned:
                is_current = True
                current_assigned = True
            nodes.append(
                {
                    "id": ms.id,
                    "title": ms.title,
                    "is_completed": ms.is_completed,
                    "is_current": is_current,
                    "target_date": ms.target_date,
                }
            )
        tracks.append(
            {
                "goal": goal,
                "progress": goal.milestone_stats,
                "milestones": nodes,
            }
        )
    return tracks


def _build_recent_achievements(user: User, *, limit: int = 6) -> list[dict]:
    """Assemble recent personal wins across milestones, fulfilled commitments, and self-efficacy."""
    wins: list[dict] = []

    completed_milestones = list(
        db.session.scalars(
            select(GoalMilestone)
            .join(Goal, GoalMilestone.goal_id == Goal.id)
            .options(selectinload(GoalMilestone.goal))
            .where(Goal.user_id == user.id, GoalMilestone.is_completed.is_(True))
            .order_by(GoalMilestone.completed_at.desc().nulls_last(), GoalMilestone.updated_at.desc())
            .limit(4)
        ).all()
    )
    for ms in completed_milestones:
        ts = ms.completed_at or ms.updated_at
        local_ts = to_local_datetime(ts, user.timezone)
        wins.append(
            {
                "kind": "milestone",
                "kind_label": "Milestone",
                "title": f"{ms.goal.title}: {ms.title}",
                "date_label": local_ts.strftime("%b %d"),
                "timestamp": ts,
            }
        )

    fulfilled_commitments = list(
        db.session.scalars(
            select(PersonalCommitment)
            .where(
                PersonalCommitment.user_id == user.id,
                PersonalCommitment.status == "fulfilled",
            )
            .order_by(PersonalCommitment.resolved_at.desc().nulls_last(), PersonalCommitment.updated_at.desc())
            .limit(4)
        ).all()
    )
    for cm in fulfilled_commitments:
        ts = cm.resolved_at or cm.updated_at
        local_ts = to_local_datetime(ts, user.timezone)
        wins.append(
            {
                "kind": "commitment",
                "kind_label": "Kept Promise",
                "title": cm.title,
                "date_label": local_ts.strftime("%b %d"),
                "timestamp": ts,
            }
        )

    efficacy_records = list(
        db.session.scalars(
            select(SelfEfficacyRecord)
            .where(SelfEfficacyRecord.user_id == user.id)
            .order_by(SelfEfficacyRecord.record_date.desc(), SelfEfficacyRecord.id.desc())
            .limit(4)
        ).all()
    )
    for rec in efficacy_records:
        wins.append(
            {
                "kind": "efficacy",
                "kind_label": "Evidence",
                "title": rec.title,
                "date_label": rec.record_date.strftime("%b %d"),
                "timestamp": rec.created_at,
            }
        )

    wins.sort(key=lambda item: item["timestamp"], reverse=True)
    return wins[:limit]


def _build_recent_activity(user: User, *, limit: int = 8) -> list[dict]:
    """Assemble recent habit logs, completed tasks, and mastery evidence ordered by recency."""
    events: list[dict] = []

    recent_logs = list(
        db.session.scalars(
            select(HabitLog)
            .options(selectinload(HabitLog.habit))
            .where(HabitLog.user_id == user.id)
            .order_by(HabitLog.updated_at.desc(), HabitLog.id.desc())
            .limit(6)
        ).all()
    )
    for entry in recent_logs:
        ts = entry.completed_at or entry.updated_at
        events.append(
            {
                "kind": "habit",
                "title": entry.habit.title,
                "status": entry.status,
                "date": entry.log_date,
                "timestamp": ts,
                "local_timestamp": to_local_datetime(ts, user.timezone),
                "url_id": entry.habit_id,
            }
        )

    recent_tasks = list(
        db.session.scalars(
            select(DailyTask)
            .where(DailyTask.user_id == user.id, DailyTask.status == "completed")
            .order_by(DailyTask.completed_at.desc().nulls_last(), DailyTask.updated_at.desc())
            .limit(4)
        ).all()
    )
    for task in recent_tasks:
        ts = task.completed_at or task.updated_at
        events.append(
            {
                "kind": "task",
                "title": task.title,
                "status": "completed",
                "date": task.scheduled_date,
                "timestamp": ts,
                "local_timestamp": to_local_datetime(ts, user.timezone),
                "url_id": task.id,
            }
        )

    recent_ev = list(
        db.session.scalars(
            select(MasteryEvidence)
            .where(MasteryEvidence.user_id == user.id)
            .order_by(MasteryEvidence.created_at.desc())
            .limit(4)
        ).all()
    )
    for ev in recent_ev:
        events.append(
            {
                "kind": "evidence",
                "title": ev.summary,
                "status": ev.source_type,
                "date": ev.evidence_date,
                "timestamp": ev.created_at,
                "local_timestamp": to_local_datetime(ev.created_at, user.timezone),
                "url_id": ev.identity_id,
            }
        )

    events.sort(key=lambda item: item["timestamp"], reverse=True)
    return events[:limit]
