"""Comprehensive Behavioral Analytics service powered by real database records.

Computes separate, transparent indicators (Habit Consistency, Task Completion,
Commitment Fulfillment, Focus Time), 12-week heatmaps, week/month/habit/period
comparisons, Goal Progress, Identity Evidence, behavioral pattern insights,
FullCalendar event feeds, and interpretive explanations.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.domain.constants import FOCUS_WORK_TYPES, OBSTACLE_TAG_LABELS
from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.focus_session import FocusSession
from app.models.goal import Goal
from app.models.habit import Habit, HabitLog, HabitRevision
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.psychology import DailyReflection, DiscomfortChallenge
from app.models.task import DailyTask
from app.models.user import User
from app.services.commitment_service import compute_self_trust_analytics
from app.services.daily_tracking_service import (
    get_effective_schedule_for_date,
    is_habit_scheduled_on_date,
)
from app.services.timezone_service import local_now, to_local_datetime

WEEKDAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
RANGE_DAYS_MAP = {"7d": 7, "14d": 14, "30d": 30, "90d": 90}


class AnalyticsValidationError(ValueError):
    """Raised when analytics date bounds or filter inputs are invalid."""


def resolve_period_bounds(
    *,
    range_key: str = "30d",
    start_date: date | None = None,
    end_date: date | None = None,
    reference_date: date,
) -> dict:
    """Resolve current and immediately preceding comparison date ranges."""
    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise AnalyticsValidationError("Start date cannot be after end date.")
        if (end_date - start_date).days > 366:
            raise AnalyticsValidationError("Custom analytics range cannot exceed 366 days.")
        cur_start, cur_end = start_date, end_date
        resolved_key = "custom"
    else:
        resolved_key = range_key if range_key in RANGE_DAYS_MAP else "30d"
        days = RANGE_DAYS_MAP[resolved_key]
        cur_end = reference_date
        cur_start = cur_end - timedelta(days=days - 1)

    span_days = (cur_end - cur_start).days + 1
    prev_end = cur_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span_days - 1)

    return {
        "range_key": resolved_key,
        "start_date": cur_start,
        "end_date": cur_end,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "span_days": span_days,
    }


def _month_bounds(ref: date) -> tuple[date, date]:
    start = ref.replace(day=1)
    if ref.month == 12:
        next_month = ref.replace(year=ref.year + 1, month=1, day=1)
    else:
        next_month = ref.replace(month=ref.month + 1, day=1)
    return start, next_month - timedelta(days=1)


def _prev_month_bounds(ref: date) -> tuple[date, date]:
    cur_start = ref.replace(day=1)
    prev_end = cur_start - timedelta(days=1)
    return prev_end.replace(day=1), prev_end


def _time_bucket(t: time | None) -> str:
    if t is None:
        return "Anytime"
    if t.hour < 12:
        return "Morning"
    if t.hour < 17:
        return "Afternoon"
    return "Evening"


def _evaluate_habits_in_range(
    habits: list[Habit],
    logs_by_habit_date: dict[tuple[int, date], HabitLog],
    *,
    start_date: date,
    end_date: date,
    local_today: date,
) -> dict:
    """Evaluate every habit across [start_date, end_date] honoring historical schedules & open today."""
    effective_end = min(end_date, local_today)
    if effective_end < start_date:
        return {
            "completed": 0,
            "minimum_version": 0,
            "partial": 0,
            "skipped": 0,
            "missed": 0,
            "open_today": 0,
            "eligible_total": 0,
            "show_ups": 0,
            "rate_pct": None,
            "by_habit": {},
            "by_date": {},
            "by_weekday": {i: {"show_ups": 0, "eligible": 0} for i in range(7)},
            "by_time_bucket": defaultdict(lambda: {"show_ups": 0, "eligible": 0}),
        }

    total_counts = Counter()
    by_date: dict[date, dict[str, int]] = defaultdict(lambda: {"show_ups": 0, "eligible": 0, "missed": 0})
    by_weekday = {i: {"show_ups": 0, "eligible": 0} for i in range(7)}
    by_time_bucket: dict[str, dict[str, int]] = defaultdict(lambda: {"show_ups": 0, "eligible": 0})
    by_habit: dict[int, dict] = {}

    # Precompute weekly show-ups per habit for times_per_week adherence
    weekly_show_ups: dict[tuple[int, date], int] = defaultdict(int)
    for (hid, log_d), entry in logs_by_habit_date.items():
        if entry.status in ("completed", "minimum_version"):
            wk_start = log_d - timedelta(days=log_d.weekday())
            weekly_show_ups[(hid, wk_start)] += 1

    for habit in habits:
        h_stats = {
            "habit": habit,
            "completed": 0,
            "minimum_version": 0,
            "partial": 0,
            "skipped": 0,
            "missed": 0,
            "open_today": 0,
            "eligible_total": 0,
            "show_ups": 0,
            "rate_pct": None,
            "obstacles": Counter(),
        }

        cursor = max(start_date, habit.start_date)
        while cursor <= effective_end:
            log = logs_by_habit_date.get((habit.id, cursor))
            schedule = get_effective_schedule_for_date(habit, cursor)
            scheduled = is_habit_scheduled_on_date(habit, schedule, cursor)
            bucket = _time_bucket(schedule.preferred_time if schedule else None)
            wd = cursor.weekday()

            if log is not None:
                if log.obstacle_tag:
                    h_stats["obstacles"][log.obstacle_tag] += 1

                if log.status == "completed":
                    h_stats["completed"] += 1
                    h_stats["show_ups"] += 1
                    h_stats["eligible_total"] += 1
                    total_counts["completed"] += 1
                    by_date[cursor]["show_ups"] += 1
                    by_date[cursor]["eligible"] += 1
                    by_weekday[wd]["show_ups"] += 1
                    by_weekday[wd]["eligible"] += 1
                    by_time_bucket[bucket]["show_ups"] += 1
                    by_time_bucket[bucket]["eligible"] += 1
                elif log.status == "minimum_version":
                    h_stats["minimum_version"] += 1
                    h_stats["show_ups"] += 1
                    h_stats["eligible_total"] += 1
                    total_counts["minimum_version"] += 1
                    by_date[cursor]["show_ups"] += 1
                    by_date[cursor]["eligible"] += 1
                    by_weekday[wd]["show_ups"] += 1
                    by_weekday[wd]["eligible"] += 1
                    by_time_bucket[bucket]["show_ups"] += 1
                    by_time_bucket[bucket]["eligible"] += 1
                elif log.status == "partially_completed":
                    h_stats["partial"] += 1
                    h_stats["eligible_total"] += 1
                    total_counts["partial"] += 1
                    by_date[cursor]["eligible"] += 1
                    by_weekday[wd]["eligible"] += 1
                    by_time_bucket[bucket]["eligible"] += 1
                elif log.status == "skipped_intentionally":
                    h_stats["skipped"] += 1
                    total_counts["skipped"] += 1
                elif log.status == "missed":
                    h_stats["missed"] += 1
                    h_stats["eligible_total"] += 1
                    total_counts["missed"] += 1
                    by_date[cursor]["eligible"] += 1
                    by_date[cursor]["missed"] += 1
                    by_weekday[wd]["eligible"] += 1
                    by_time_bucket[bucket]["eligible"] += 1
                elif log.status == "in_progress":
                    if cursor < local_today:
                        h_stats["missed"] += 1
                        h_stats["eligible_total"] += 1
                        total_counts["missed"] += 1
                        by_date[cursor]["eligible"] += 1
                        by_date[cursor]["missed"] += 1
                        by_weekday[wd]["eligible"] += 1
                        by_time_bucket[bucket]["eligible"] += 1
                    else:
                        h_stats["open_today"] += 1
                        total_counts["open_today"] += 1
            elif scheduled and habit.status == "active":
                is_flexible = schedule is not None and schedule.schedule_type == "times_per_week"
                if is_flexible:
                    wk_start = cursor - timedelta(days=cursor.weekday())
                    wk_end = wk_start + timedelta(days=6)
                    target_pw = schedule.times_per_week or 1
                    if cursor < local_today and wk_end < local_today:
                        done_in_wk = weekly_show_ups.get((habit.id, wk_start), 0)
                        if done_in_wk < target_pw and cursor == wk_end:
                            # Count shortfall once per closed week instead of 7x
                            h_stats["missed"] += 1
                            h_stats["eligible_total"] += 1
                            total_counts["missed"] += 1
                            by_date[cursor]["eligible"] += 1
                            by_date[cursor]["missed"] += 1
                else:
                    if cursor < local_today:
                        h_stats["missed"] += 1
                        h_stats["eligible_total"] += 1
                        total_counts["missed"] += 1
                        by_date[cursor]["eligible"] += 1
                        by_date[cursor]["missed"] += 1
                        by_weekday[wd]["eligible"] += 1
                        by_time_bucket[bucket]["eligible"] += 1
                    else:
                        h_stats["open_today"] += 1
                        total_counts["open_today"] += 1

            cursor += timedelta(days=1)

        if h_stats["eligible_total"] > 0:
            h_stats["rate_pct"] = round((h_stats["show_ups"] / h_stats["eligible_total"]) * 100)
        by_habit[habit.id] = h_stats

    eligible_total = sum(h["eligible_total"] for h in by_habit.values())
    show_ups = total_counts["completed"] + total_counts["minimum_version"]
    rate_pct = round((show_ups / eligible_total) * 100) if eligible_total > 0 else None

    return {
        "completed": total_counts["completed"],
        "minimum_version": total_counts["minimum_version"],
        "partial": total_counts["partial"],
        "skipped": total_counts["skipped"],
        "missed": total_counts["missed"],
        "open_today": total_counts["open_today"],
        "eligible_total": eligible_total,
        "show_ups": show_ups,
        "rate_pct": rate_pct,
        "by_habit": by_habit,
        "by_date": by_date,
        "by_weekday": by_weekday,
        "by_time_bucket": by_time_bucket,
    }


def _evaluate_tasks_in_range(tasks: list[DailyTask], *, start_date: date, end_date: date) -> dict:
    in_range = [
        t
        for t in tasks
        if start_date <= t.scheduled_date <= end_date and t.status != "cancelled"
    ]
    completed = sum(1 for t in in_range if t.status == "completed")
    total = len(in_range)
    rescheduled = sum(t.rescheduled_count for t in in_range)
    rate_pct = round((completed / total) * 100) if total > 0 else None
    return {
        "completed": completed,
        "total": total,
        "rescheduled_count": rescheduled,
        "rate_pct": rate_pct,
    }


def _evaluate_focus_in_range(
    sessions: list[FocusSession],
    *,
    start_date: date,
    end_date: date,
) -> dict:
    in_range = [
        s
        for s in sessions
        if start_date <= s.session_date <= end_date
        and s.session_type in FOCUS_WORK_TYPES
        and s.status != "in_progress"
    ]
    total_minutes = sum(s.actual_minutes for s in in_range)
    completed_sessions = sum(1 for s in in_range if s.status == "completed")
    interrupted_sessions = sum(1 for s in in_range if s.status == "interrupted")
    avg_minutes = round(total_minutes / len(in_range)) if in_range else 0
    return {
        "total_minutes": total_minutes,
        "total_hours": round(total_minutes / 60, 1),
        "sessions_count": len(in_range),
        "completed_sessions": completed_sessions,
        "interrupted_sessions": interrupted_sessions,
        "avg_minutes": avg_minutes,
    }


def _commitment_metrics_in_range(
    commitments: list[PersonalCommitment],
    *,
    start_date: date,
    end_date: date,
    local_today: date,
) -> dict:
    effective_end = min(end_date, local_today)
    due_in_range = [
        c
        for c in commitments
        if start_date <= c.due_date <= effective_end
    ]
    fulfilled = sum(1 for c in due_in_range if c.status == "fulfilled")
    missed = sum(1 for c in due_in_range if c.status == "missed" and not c.is_legitimate_exception)
    excluded = sum(
        1
        for c in due_in_range
        if c.status in ("cancelled", "rescheduled", "excused") or c.is_legitimate_exception
    )
    eligible = fulfilled + missed
    rate_pct = round((fulfilled / eligible) * 100) if eligible > 0 else None
    return {
        "fulfilled": fulfilled,
        "missed": missed,
        "excluded_count": excluded,
        "eligible": eligible,
        "rate_pct": rate_pct,
    }


def _heatmap_level(show_ups: int, eligible: int) -> int:
    if show_ups == 0:
        return 0
    if eligible <= 0:
        return 2
    ratio = show_ups / eligible
    if ratio >= 0.9:
        return 4
    if ratio >= 0.65:
        return 3
    if ratio >= 0.35:
        return 2
    return 1


def build_analytics_overview(
    user: User,
    *,
    range_key: str = "30d",
    start_date: date | None = None,
    end_date: date | None = None,
    habit_ids: list[int] | None = None,
    now_utc: datetime | None = None,
) -> dict:
    """Build all 8 analytics dimensions, visualizations, comparisons, and behavioral interpretations."""
    today_local = local_now(user.timezone, now_utc=now_utc).date()
    bounds = resolve_period_bounds(
        range_key=range_key,
        start_date=start_date,
        end_date=end_date,
        reference_date=today_local,
    )
    cur_start: date = bounds["start_date"]
    cur_end: date = bounds["end_date"]
    prev_start: date = bounds["prev_start"]
    prev_end: date = bounds["prev_end"]

    # Load all user data once for fast in-memory aggregation across windows
    habits = list(
        db.session.scalars(
            select(Habit)
            .options(selectinload(Habit.schedules))
            .where(Habit.user_id == user.id)
            .order_by(Habit.title.asc())
        ).all()
    )
    all_logs = list(
        db.session.scalars(select(HabitLog).where(HabitLog.user_id == user.id)).all()
    )
    logs_by_habit_date: dict[tuple[int, date], HabitLog] = {
        (log.habit_id, log.log_date): log for log in all_logs
    }
    all_tasks = list(
        db.session.scalars(select(DailyTask).where(DailyTask.user_id == user.id)).all()
    )
    all_commitments = list(
        db.session.scalars(select(PersonalCommitment).where(PersonalCommitment.user_id == user.id)).all()
    )
    all_focus = list(
        db.session.scalars(select(FocusSession).where(FocusSession.user_id == user.id)).all()
    )
    all_goals = list(
        db.session.scalars(
            select(Goal)
            .options(selectinload(Goal.identity), selectinload(Goal.milestones))
            .where(Goal.user_id == user.id)
            .order_by(Goal.status.asc(), Goal.id.asc())
        ).all()
    )
    all_identities = list(
        db.session.scalars(
            select(Identity).where(Identity.user_id == user.id).order_by(Identity.name.asc())
        ).all()
    )
    all_reflections = list(
        db.session.scalars(select(DailyReflection).where(DailyReflection.user_id == user.id)).all()
    )
    all_challenges = list(
        db.session.scalars(select(DiscomfortChallenge).where(DiscomfortChallenge.user_id == user.id)).all()
    )
    all_evidence = list(
        db.session.scalars(select(MasteryEvidence).where(MasteryEvidence.user_id == user.id)).all()
    )
    all_revisions = list(
        db.session.scalars(select(HabitRevision).where(HabitRevision.user_id == user.id)).all()
    )

    # 1. Current & Previous Period Evaluations
    habit_eval = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=cur_start, end_date=cur_end, local_today=today_local
    )
    prev_habit_eval = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=prev_start, end_date=prev_end, local_today=today_local
    )

    task_eval = _evaluate_tasks_in_range(all_tasks, start_date=cur_start, end_date=cur_end)
    prev_task_eval = _evaluate_tasks_in_range(all_tasks, start_date=prev_start, end_date=prev_end)

    focus_eval = _evaluate_focus_in_range(all_focus, start_date=cur_start, end_date=cur_end)
    prev_focus_eval = _evaluate_focus_in_range(all_focus, start_date=prev_start, end_date=prev_end)

    if bounds["range_key"] == "custom":
        comm_eval = _commitment_metrics_in_range(
            all_commitments, start_date=cur_start, end_date=cur_end, local_today=today_local
        )
    else:
        st_analytics = compute_self_trust_analytics(
            user.id,
            period="30d" if bounds["range_key"] in ("7d", "14d", "30d") else "90d",
            reference_date=today_local,
        )
        comm_eval = {
            "fulfilled": st_analytics["fulfilled_count"],
            "missed": st_analytics["missed_count"],
            "excluded_count": st_analytics["cancelled_count"] + st_analytics["excused_count"] + st_analytics["rescheduled_count"],
            "eligible": st_analytics["eligible_count"],
            "rate_pct": st_analytics["consistency_pct"],
        }

    # Separate Indicators with transparent formulas & interpretations
    indicators = {
        "habit_consistency": {
            "rate_pct": habit_eval["rate_pct"],
            "show_ups": habit_eval["show_ups"],
            "completed": habit_eval["completed"],
            "minimum_version": habit_eval["minimum_version"],
            "partial": habit_eval["partial"],
            "missed": habit_eval["missed"],
            "skipped": habit_eval["skipped"],
            "eligible_total": habit_eval["eligible_total"],
            "formula": (
                f"{habit_eval['show_ups']} show-ups (completed + 2-min) ÷ "
                f"{habit_eval['eligible_total']} scheduled eligible occurrences"
                if habit_eval["eligible_total"] > 0
                else "No closed scheduled habit occurrences in this period yet."
            ),
            "interpretation": (
                f"{habit_eval['rate_pct']}% show-up consistency across {habit_eval['eligible_total']} scheduled occurrences "
                f"(including {habit_eval['minimum_version']} 2-minute minimum wins)."
                if habit_eval["rate_pct"] is not None
                else "Log scheduled habits to start building your consistency baseline."
            ),
        },
        "task_completion": {
            "rate_pct": task_eval["rate_pct"],
            "completed": task_eval["completed"],
            "total": task_eval["total"],
            "rescheduled_count": task_eval["rescheduled_count"],
            "formula": (
                f"{task_eval['completed']} completed ÷ {task_eval['total']} non-cancelled tasks"
                if task_eval["total"] > 0
                else "No daily tasks scheduled in this window."
            ),
            "interpretation": (
                f"Finished {task_eval['completed']} of {task_eval['total']} planned tasks ({task_eval['rate_pct']}%)."
                if task_eval["rate_pct"] is not None
                else "Add concrete tasks on Today's dashboard to measure task follow-through separately from habits."
            ),
        },
        "commitment_fulfillment": {
            "rate_pct": comm_eval["rate_pct"],
            "fulfilled": comm_eval["fulfilled"],
            "missed": comm_eval["missed"],
            "eligible": comm_eval["eligible"],
            "excluded_count": comm_eval["excluded_count"],
            "formula": (
                f"{comm_eval['fulfilled']} fulfilled ÷ {comm_eval['eligible']} eligible due commitments "
                f"({comm_eval['excluded_count']} cancelled/excused/rescheduled excluded)"
                if comm_eval["eligible"] > 0
                else "No eligible due commitments resolved in this window."
            ),
            "interpretation": (
                f"Honored {comm_eval['fulfilled']} of {comm_eval['eligible']} eligible promises."
                if comm_eval["rate_pct"] is not None
                else "Make and close bounded personal commitments to track follow-through."
            ),
        },
        "focus_time": {
            **focus_eval,
            "formula": f"{focus_eval['total_minutes']} focused minutes across {focus_eval['sessions_count']} session(s)",
            "interpretation": (
                f"Logged {focus_eval['total_hours']}h ({focus_eval['total_minutes']}m) of intentional focus; "
                f"{focus_eval['completed_sessions']} completed cleanly."
                if focus_eval["sessions_count"] > 0
                else "Log focus sessions to measure deep work independently of habit counts."
            ),
        },
    }

    # 2. 12-Week (84-day) Habit Consistency Heatmap
    heat_end = today_local
    heat_start = heat_end - timedelta(days=83)
    heat_eval = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=heat_start, end_date=heat_end, local_today=today_local
    )
    heatmap_cells = []
    active_heat_days = 0
    for offset in range(84):
        d = heat_start + timedelta(days=offset)
        day_data = heat_eval["by_date"].get(d, {"show_ups": 0, "eligible": 0})
        if day_data["show_ups"] > 0:
            active_heat_days += 1
        heatmap_cells.append(
            {
                "date": d.isoformat(),
                "label": d.strftime("%b %d"),
                "show_ups": day_data["show_ups"],
                "eligible": day_data["eligible"],
                "level": _heatmap_level(day_data["show_ups"], day_data["eligible"]),
            }
        )
    heatmap = {
        "start_date": heat_start.isoformat(),
        "end_date": heat_end.isoformat(),
        "active_days": active_heat_days,
        "cells": heatmap_cells,
        "interpretation": f"You showed up on {active_heat_days} of the last 84 days. Darker cells indicate days where most scheduled habits were completed or honored with a 2-minute win.",
    }

    # 3. Current Week vs Previous Week Comparison (Mon..Sun)
    cur_week_start = today_local - timedelta(days=today_local.weekday())
    cur_week_end = cur_week_start + timedelta(days=6)
    prev_week_start = cur_week_start - timedelta(days=7)
    prev_week_end = cur_week_start - timedelta(days=1)

    cur_wk_habit = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=cur_week_start, end_date=cur_week_end, local_today=today_local
    )
    prev_wk_habit = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=prev_week_start, end_date=prev_week_end, local_today=today_local
    )
    cur_wk_tasks = _evaluate_tasks_in_range(all_tasks, start_date=cur_week_start, end_date=cur_week_end)
    prev_wk_tasks = _evaluate_tasks_in_range(all_tasks, start_date=prev_week_start, end_date=prev_week_end)
    cur_wk_focus = _evaluate_focus_in_range(all_focus, start_date=cur_week_start, end_date=cur_week_end)
    prev_wk_focus = _evaluate_focus_in_range(all_focus, start_date=prev_week_start, end_date=prev_week_end)

    cur_wk_daily_showups = [
        cur_wk_habit["by_date"].get(cur_week_start + timedelta(days=i), {}).get("show_ups", 0)
        for i in range(7)
    ]
    prev_wk_daily_showups = [
        prev_wk_habit["by_date"].get(prev_week_start + timedelta(days=i), {}).get("show_ups", 0)
        for i in range(7)
    ]

    wk_showup_delta = cur_wk_habit["show_ups"] - prev_wk_habit["show_ups"]
    weekly_comparison = {
        "labels": WEEKDAY_NAMES,
        "current_week_range": f"{cur_week_start.strftime('%b %d')}–{cur_week_end.strftime('%b %d')}",
        "previous_week_range": f"{prev_week_start.strftime('%b %d')}–{prev_week_end.strftime('%b %d')}",
        "current_daily_showups": cur_wk_daily_showups,
        "previous_daily_showups": prev_wk_daily_showups,
        "current_totals": {
            "habit_show_ups": cur_wk_habit["show_ups"],
            "habit_rate_pct": cur_wk_habit["rate_pct"],
            "tasks_completed": cur_wk_tasks["completed"],
            "focus_minutes": cur_wk_focus["total_minutes"],
        },
        "previous_totals": {
            "habit_show_ups": prev_wk_habit["show_ups"],
            "habit_rate_pct": prev_wk_habit["rate_pct"],
            "tasks_completed": prev_wk_tasks["completed"],
            "focus_minutes": prev_wk_focus["total_minutes"],
        },
        "deltas": {
            "habit_show_ups": wk_showup_delta,
            "tasks_completed": cur_wk_tasks["completed"] - prev_wk_tasks["completed"],
            "focus_minutes": cur_wk_focus["total_minutes"] - prev_wk_focus["total_minutes"],
        },
        "interpretation": (
            f"This week has {cur_wk_habit['show_ups']} habit show-ups compared to {prev_wk_habit['show_ups']} last week "
            f"({wk_showup_delta:+d}), and {cur_wk_focus['total_minutes']} focus minutes vs {prev_wk_focus['total_minutes']}m previously."
        ),
    }

    # 4. Current Month vs Previous Month Comparison
    cur_mo_start, cur_mo_end = _month_bounds(today_local)
    prev_mo_start, prev_mo_end = _prev_month_bounds(today_local)

    cur_mo_habit = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=cur_mo_start, end_date=cur_mo_end, local_today=today_local
    )
    prev_mo_habit = _evaluate_habits_in_range(
        habits, logs_by_habit_date, start_date=prev_mo_start, end_date=prev_mo_end, local_today=today_local
    )
    cur_mo_tasks = _evaluate_tasks_in_range(all_tasks, start_date=cur_mo_start, end_date=cur_mo_end)
    prev_mo_tasks = _evaluate_tasks_in_range(all_tasks, start_date=prev_mo_start, end_date=prev_mo_end)
    cur_mo_comm = _commitment_metrics_in_range(
        all_commitments, start_date=cur_mo_start, end_date=cur_mo_end, local_today=today_local
    )
    prev_mo_comm = _commitment_metrics_in_range(
        all_commitments, start_date=prev_mo_start, end_date=prev_mo_end, local_today=today_local
    )
    cur_mo_focus = _evaluate_focus_in_range(all_focus, start_date=cur_mo_start, end_date=cur_mo_end)
    prev_mo_focus = _evaluate_focus_in_range(all_focus, start_date=prev_mo_start, end_date=prev_mo_end)

    monthly_comparison = {
        "current_month_label": cur_mo_start.strftime("%B %Y"),
        "previous_month_label": prev_mo_start.strftime("%B %Y"),
        "labels": ["Habit Consistency %", "Task Completion %", "Commitment Fulfillment %"],
        "current_rates": [
            cur_mo_habit["rate_pct"] or 0,
            cur_mo_tasks["rate_pct"] or 0,
            cur_mo_comm["rate_pct"] or 0,
        ],
        "previous_rates": [
            prev_mo_habit["rate_pct"] or 0,
            prev_mo_tasks["rate_pct"] or 0,
            prev_mo_comm["rate_pct"] or 0,
        ],
        "current_totals": {
            "habit_rate_pct": cur_mo_habit["rate_pct"],
            "task_rate_pct": cur_mo_tasks["rate_pct"],
            "commitment_rate_pct": cur_mo_comm["rate_pct"],
            "focus_minutes": cur_mo_focus["total_minutes"],
        },
        "previous_totals": {
            "habit_rate_pct": prev_mo_habit["rate_pct"],
            "task_rate_pct": prev_mo_tasks["rate_pct"],
            "commitment_rate_pct": prev_mo_comm["rate_pct"],
            "focus_minutes": prev_mo_focus["total_minutes"],
        },
        "interpretation": (
            f"Comparing {cur_mo_start.strftime('%B')} against {prev_mo_start.strftime('%B')}: "
            f"Habit consistency is {cur_mo_habit['rate_pct'] if cur_mo_habit['rate_pct'] is not None else 'N/A'}% "
            f"(vs {prev_mo_habit['rate_pct'] if prev_mo_habit['rate_pct'] is not None else 'N/A'}%), "
            f"and focus time is {cur_mo_focus['total_minutes']}m (vs {prev_mo_focus['total_minutes']}m)."
        ),
    }

    # 5. Completion Distribution (Selected Period)
    completion_distribution = {
        "labels": ["Completed", "2-Min Win", "Partial", "Intentional Skip", "Missed"],
        "values": [
            habit_eval["completed"],
            habit_eval["minimum_version"],
            habit_eval["partial"],
            habit_eval["skipped"],
            habit_eval["missed"],
        ],
        "interpretation": (
            f"{habit_eval['minimum_version']} of your {habit_eval['show_ups']} habit show-ups came from 2-minute minimum versions—"
            "preserving continuity on busy or low-energy days."
            if habit_eval["show_ups"] > 0
            else "No completed or missed habit logs recorded in this period yet."
        ),
    }

    # 6. Focus Time Charts (Daily Series + By Identity)
    focus_by_day: dict[date, int] = defaultdict(int)
    focus_by_identity_map: dict[str, int] = defaultdict(int)
    identities_by_id = {i.id: i for i in all_identities}
    for s in all_focus:
        if cur_start <= s.session_date <= cur_end and s.session_type in FOCUS_WORK_TYPES and s.status != "in_progress":
            focus_by_day[s.session_date] += s.actual_minutes
            id_name = identities_by_id[s.identity_id].name if s.identity_id in identities_by_id else "Unlinked Focus"
            focus_by_identity_map[id_name] += s.actual_minutes

    focus_dates = [cur_start + timedelta(days=i) for i in range(bounds["span_days"])]
    focus_charts = {
        "daily_labels": [d.strftime("%b %d") for d in focus_dates],
        "daily_minutes": [focus_by_day.get(d, 0) for d in focus_dates],
        "by_identity_labels": list(focus_by_identity_map.keys()),
        "by_identity_minutes": list(focus_by_identity_map.values()),
        "status_breakdown": {
            "completed": focus_eval["completed_sessions"],
            "interrupted": focus_eval["interrupted_sessions"],
        },
        "interpretation": indicators["focus_time"]["interpretation"],
    }

    # 7. Individual Habit Trends & Multi-Habit Comparison
    habits_by_id = {h.id: h for h in habits}
    if habit_ids:
        selected_habits = [habits_by_id[hid] for hid in habit_ids if hid in habits_by_id]
    else:
        selected_habits = [h for h in habits if h.status == "active"][:3]
        if not selected_habits:
            selected_habits = habits[:3]

    # Build weekly buckets across [cur_start, min(cur_end, today_local)]
    eff_end = min(cur_end, today_local)
    week_buckets: list[tuple[date, date]] = []
    if eff_end >= cur_start:
        wk_cursor = cur_start
        while wk_cursor <= eff_end:
            wk_stop = min(eff_end, wk_cursor + timedelta(days=6))
            week_buckets.append((wk_cursor, wk_stop))
            wk_cursor = wk_stop + timedelta(days=1)

    habit_comparison_series = []
    for h in selected_habits:
        weekly_rates = []
        for b_start, b_end in week_buckets:
            b_eval = _evaluate_habits_in_range(
                [h], logs_by_habit_date, start_date=b_start, end_date=b_end, local_today=today_local
            )
            weekly_rates.append(b_eval["rate_pct"] if b_eval["rate_pct"] is not None else 0)
        h_period = habit_eval["by_habit"].get(h.id, {})
        rev_count = sum(
            1 for r in all_revisions if r.habit_id == h.id and cur_start <= r.effective_date <= cur_end
        )
        habit_comparison_series.append(
            {
                "habit_id": h.id,
                "title": h.title,
                "rate_pct": h_period.get("rate_pct"),
                "show_ups": h_period.get("show_ups", 0),
                "missed": h_period.get("missed", 0),
                "revisions_count": rev_count,
                "weekly_rates": weekly_rates,
            }
        )

    habit_trends = {
        "bucket_labels": [f"{b[0].strftime('%b %d')}" for b in week_buckets],
        "series": habit_comparison_series,
        "interpretation": (
            f"Comparing {len(habit_comparison_series)} selected habit(s) across {len(week_buckets)} time bucket(s). "
            "Watch for dips right after schedule or target adjustments."
            if habit_comparison_series
            else "Create habits to compare individual consistency trajectories."
        ),
    }

    # 8. Goal Progress (Milestones + Linked Tasks + Focus)
    goal_progress = []
    for g in all_goals:
        ms_total = len(g.milestones)
        ms_done = sum(1 for m in g.milestones if m.is_completed)
        linked_tasks = [t for t in all_tasks if t.goal_id == g.id and t.status != "cancelled"]
        tasks_done = sum(1 for t in linked_tasks if t.status == "completed")
        goal_focus_mins = sum(
            s.actual_minutes
            for s in all_focus
            if s.goal_id == g.id and s.session_type in FOCUS_WORK_TYPES and s.status != "in_progress"
        )

        if g.status == "completed":
            pct = 100
        elif ms_total > 0:
            pct = round((ms_done / ms_total) * 100)
        else:
            pct = 0

        goal_progress.append(
            {
                "id": g.id,
                "title": g.title,
                "horizon": g.horizon,
                "priority": g.priority,
                "status": g.status,
                "identity_name": g.identity.name if g.identity else None,
                "target_date": g.target_date.isoformat() if g.target_date else None,
                "milestones_done": ms_done,
                "milestones_total": ms_total,
                "tasks_done": tasks_done,
                "tasks_total": len(linked_tasks),
                "focus_minutes": goal_focus_mins,
                "progress_pct": pct,
            }
        )

    # 9. Identity Evidence Distribution (Votes cast per identity in selected period)
    votes_by_identity: dict[int, int] = defaultdict(int)
    for log in all_logs:
        if cur_start <= log.log_date <= cur_end and log.status in ("completed", "minimum_version"):
            h = habits_by_id.get(log.habit_id)
            if h and h.identity_id:
                votes_by_identity[h.identity_id] += 1
    for c in all_commitments:
        ref_d = c.resolved_at.date() if c.resolved_at else c.due_date
        if cur_start <= ref_d <= cur_end and c.status == "fulfilled" and c.identity_id:
            votes_by_identity[c.identity_id] += 1
    for ch in all_challenges:
        if cur_start <= ch.planned_date <= cur_end and ch.status in ("completed", "modified") and ch.identity_id:
            votes_by_identity[ch.identity_id] += 1
    for s in all_focus:
        if (
            cur_start <= s.session_date <= cur_end
            and s.status == "completed"
            and s.session_type in FOCUS_WORK_TYPES
            and s.identity_id
        ):
            votes_by_identity[s.identity_id] += 1
    for ev in all_evidence:
        if cur_start <= ev.evidence_date <= cur_end and ev.source_type in ("manual", "recovery") and ev.identity_id:
            votes_by_identity[ev.identity_id] += 1

    identity_distribution = {
        "labels": [i.name for i in all_identities if votes_by_identity.get(i.id, 0) > 0],
        "counts": [votes_by_identity[i.id] for i in all_identities if votes_by_identity.get(i.id, 0) > 0],
        "colors": [i.color_hex for i in all_identities if votes_by_identity.get(i.id, 0) > 0],
        "interpretation": (
            "Distribution of concrete behavioral votes (habits, kept commitments, challenges, focus sessions, and mastery proof) across your desired identities."
            if any(votes_by_identity.values())
            else "Connect habits, commitments, or focus sessions to your identities to see evidence distribution."
        ),
    }

    # 10. Behavioral Pattern Analysis
    habit_entries = [
        v for v in habit_eval["by_habit"].values() if v["eligible_total"] >= 1
    ]
    most_consistent = sorted(
        [v for v in habit_entries if v["rate_pct"] is not None],
        key=lambda v: (v["rate_pct"], v["show_ups"]),
        reverse=True,
    )[:3]
    frequently_missed = sorted(
        [v for v in habit_entries if v["missed"] > 0],
        key=lambda v: (v["missed"], -(v["rate_pct"] or 0)),
        reverse=True,
    )[:3]

    # Common failure reasons across habits, commitments, focus
    obstacle_counts: Counter[str] = Counter()
    for v in habit_eval["by_habit"].values():
        obstacle_counts.update(v["obstacles"])
    for c in all_commitments:
        if cur_start <= c.due_date <= cur_end and c.obstacle_tag:
            obstacle_counts[c.obstacle_tag] += 1
    for s in all_focus:
        if cur_start <= s.session_date <= cur_end and s.obstacle_tag:
            obstacle_counts[s.obstacle_tag] += 1

    common_obstacles = [
        {"tag": tag, "label": OBSTACLE_TAG_LABELS.get(tag, tag), "count": cnt}
        for tag, cnt in obstacle_counts.most_common(5)
    ]

    # Scheduling problems: weekdays & time buckets with lowest consistency
    weekday_rates = []
    for wd in range(7):
        wdata = habit_eval["by_weekday"][wd]
        rate = round((wdata["show_ups"] / wdata["eligible"]) * 100) if wdata["eligible"] > 0 else None
        weekday_rates.append({"weekday": WEEKDAY_NAMES[wd], "rate_pct": rate, "eligible": wdata["eligible"]})

    weak_weekdays = [
        row for row in weekday_rates if row["rate_pct"] is not None and row["eligible"] >= 1
    ]
    weak_weekdays.sort(key=lambda r: r["rate_pct"])

    time_bucket_rates = []
    for bucket_name, bdata in habit_eval["by_time_bucket"].items():
        if bdata["eligible"] > 0:
            time_bucket_rates.append(
                {
                    "bucket": bucket_name,
                    "rate_pct": round((bdata["show_ups"] / bdata["eligible"]) * 100),
                    "eligible": bdata["eligible"],
                }
            )
    time_bucket_rates.sort(key=lambda r: r["rate_pct"])

    # Successful day patterns (>= 75% scheduled habit adherence)
    reflection_by_date = {r.reflection_date: r for r in all_reflections}
    focus_dates_set = {
        s.session_date
        for s in all_focus
        if s.status == "completed" and s.session_type in FOCUS_WORK_TYPES
    }
    successful_days = []
    other_days = []
    for d, dstats in habit_eval["by_date"].items():
        if dstats["eligible"] <= 0:
            continue
        ratio = dstats["show_ups"] / dstats["eligible"]
        if ratio >= 0.75:
            successful_days.append(d)
        else:
            other_days.append(d)

    succ_with_focus = sum(1 for d in successful_days if d in focus_dates_set)
    succ_with_reflection = sum(1 for d in successful_days if d in reflection_by_date)
    succ_energies = [
        reflection_by_date[d].energy_level
        for d in successful_days
        if d in reflection_by_date and reflection_by_date[d].energy_level is not None
    ]
    best_weekday_row = max(
        [r for r in weekday_rates if r["rate_pct"] is not None],
        key=lambda r: r["rate_pct"],
        default=None,
    )

    # Performance changes (Current vs Previous Equal Period)
    perf_changes = []
    if habit_eval["rate_pct"] is not None and prev_habit_eval["rate_pct"] is not None:
        h_diff = habit_eval["rate_pct"] - prev_habit_eval["rate_pct"]
        perf_changes.append(
            f"Habit consistency shifted {h_diff:+d}% ({prev_habit_eval['rate_pct']}% → {habit_eval['rate_pct']}%)."
        )
    if task_eval["rate_pct"] is not None and prev_task_eval["rate_pct"] is not None:
        t_diff = task_eval["rate_pct"] - prev_task_eval["rate_pct"]
        perf_changes.append(
            f"Task completion shifted {t_diff:+d}% ({prev_task_eval['rate_pct']}% → {task_eval['rate_pct']}%)."
        )
    f_diff = focus_eval["total_minutes"] - prev_focus_eval["total_minutes"]
    if focus_eval["total_minutes"] > 0 or prev_focus_eval["total_minutes"] > 0:
        perf_changes.append(
            f"Focus time changed by {f_diff:+d} minutes ({prev_focus_eval['total_minutes']}m → {focus_eval['total_minutes']}m)."
        )

    behavioral_analysis = {
        "most_consistent_habits": [
            {
                "habit_id": v["habit"].id,
                "title": v["habit"].title,
                "rate_pct": v["rate_pct"],
                "show_ups": v["show_ups"],
                "eligible": v["eligible_total"],
            }
            for v in most_consistent
        ],
        "frequently_missed_habits": [
            {
                "habit_id": v["habit"].id,
                "title": v["habit"].title,
                "missed": v["missed"],
                "rate_pct": v["rate_pct"],
                "top_obstacle": (
                    OBSTACLE_TAG_LABELS.get(v["obstacles"].most_common(1)[0][0], "")
                    if v["obstacles"]
                    else "No obstacle tag logged yet"
                ),
            }
            for v in frequently_missed
        ],
        "common_failure_reasons": common_obstacles,
        "performance_changes": perf_changes,
        "scheduling_problems": {
            "weakest_weekday": weak_weekdays[0] if weak_weekdays else None,
            "weekday_rates": weekday_rates,
            "time_bucket_rates": time_bucket_rates,
        },
        "successful_day_patterns": {
            "successful_days_count": len(successful_days),
            "total_evaluated_days": len(successful_days) + len(other_days),
            "best_weekday": best_weekday_row,
            "focus_overlap_pct": (
                round((succ_with_focus / len(successful_days)) * 100)
                if successful_days
                else None
            ),
            "reflection_overlap_pct": (
                round((succ_with_reflection / len(successful_days)) * 100)
                if successful_days
                else None
            ),
            "avg_energy": (
                round(sum(succ_energies) / len(succ_energies), 1)
                if succ_energies
                else None
            ),
        },
    }

    return {
        "bounds": {
            "range_key": bounds["range_key"],
            "start_date": cur_start.isoformat(),
            "end_date": cur_end.isoformat(),
            "span_days": bounds["span_days"],
        },
        "indicators": indicators,
        "heatmap": heatmap,
        "weekly_comparison": weekly_comparison,
        "monthly_comparison": monthly_comparison,
        "completion_distribution": completion_distribution,
        "focus_charts": focus_charts,
        "habit_trends": habit_trends,
        "goal_progress": goal_progress,
        "identity_distribution": identity_distribution,
        "behavioral_analysis": behavioral_analysis,
        "all_habits": [{"id": h.id, "title": h.title} for h in habits],
        "selected_habit_ids": [h.id for h in selected_habits],
    }


def build_calendar_events(
    user: User,
    *,
    start_date: date,
    end_date: date,
    now_utc: datetime | None = None,
) -> list[dict]:
    """Generate FullCalendar-compatible behavioral events across [start_date, end_date]."""
    today_local = local_now(user.timezone, now_utc=now_utc).date()
    events: list[dict] = []

    habits = list(db.session.scalars(select(Habit).where(Habit.user_id == user.id)).all())
    logs = list(
        db.session.scalars(
            select(HabitLog).where(
                HabitLog.user_id == user.id,
                HabitLog.log_date >= start_date,
                HabitLog.log_date <= end_date,
            )
        ).all()
    )
    logs_map = {(l.habit_id, l.log_date): l for l in logs}
    hab_eval = _evaluate_habits_in_range(
        habits, logs_map, start_date=start_date, end_date=end_date, local_today=today_local
    )

    for d, stats in sorted(hab_eval["by_date"].items()):
        if stats["eligible"] == 0 and stats["show_ups"] == 0:
            continue
        ratio = stats["show_ups"] / stats["eligible"] if stats["eligible"] > 0 else 1.0
        color = "#2F855A" if ratio >= 0.8 else ("#0F766E" if ratio >= 0.5 else "#B45309")
        events.append(
            {
                "id": f"habits-{d.isoformat()}",
                "title": f"Habits: {stats['show_ups']}/{stats['eligible']}",
                "start": d.isoformat(),
                "allDay": True,
                "backgroundColor": color,
                "borderColor": color,
                "extendedProps": {"type": "habits", "date": d.isoformat()},
            }
        )

    focus_rows = list(
        db.session.scalars(
            select(FocusSession).where(
                FocusSession.user_id == user.id,
                FocusSession.session_date >= start_date,
                FocusSession.session_date <= end_date,
            )
        ).all()
    )
    for s in focus_rows:
        if s.session_type not in FOCUS_WORK_TYPES or s.status == "in_progress":
            continue
        events.append(
            {
                "id": f"focus-{s.id}",
                "title": f"Focus: {s.actual_minutes}m",
                "start": s.session_date.isoformat(),
                "allDay": True,
                "backgroundColor": "#1E40AF",
                "borderColor": "#1E40AF",
                "extendedProps": {"type": "focus", "date": s.session_date.isoformat()},
            }
        )

    commitments = list(
        db.session.scalars(
            select(PersonalCommitment).where(
                PersonalCommitment.user_id == user.id,
                PersonalCommitment.due_date >= start_date,
                PersonalCommitment.due_date <= end_date,
            )
        ).all()
    )
    for c in commitments:
        color = "#166534" if c.status == "fulfilled" else "#334155"
        events.append(
            {
                "id": f"comm-{c.id}",
                "title": f"Promise: {c.title}",
                "start": c.due_date.isoformat(),
                "allDay": True,
                "backgroundColor": color,
                "borderColor": color,
                "extendedProps": {"type": "commitment", "date": c.due_date.isoformat()},
            }
        )

    reflections = list(
        db.session.scalars(
            select(DailyReflection).where(
                DailyReflection.user_id == user.id,
                DailyReflection.reflection_date >= start_date,
                DailyReflection.reflection_date <= end_date,
            )
        ).all()
    )
    for r in reflections:
        events.append(
            {
                "id": f"refl-{r.id}",
                "title": "Daily Reflection",
                "start": r.reflection_date.isoformat(),
                "allDay": True,
                "backgroundColor": "#6D28D9",
                "borderColor": "#6D28D9",
                "extendedProps": {"type": "reflection", "date": r.reflection_date.isoformat()},
            }
        )

    return events


def build_day_detail(user: User, *, target_date: date, now_utc: datetime | None = None) -> dict:
    """Return full behavioral breakdown for a single calendar date clicked in FullCalendar."""
    today_local = local_now(user.timezone, now_utc=now_utc).date()
    habits = list(db.session.scalars(select(Habit).where(Habit.user_id == user.id)).all())
    logs = list(
        db.session.scalars(
            select(HabitLog).where(
                HabitLog.user_id == user.id,
                HabitLog.log_date == target_date,
            )
        ).all()
    )
    logs_map = {(l.habit_id, l.log_date): l for l in logs}
    hab_eval = _evaluate_habits_in_range(
        habits, logs_map, start_date=target_date, end_date=target_date, local_today=today_local
    )

    habit_rows = []
    for hid, hdata in hab_eval["by_habit"].items():
        if hdata["eligible_total"] > 0 or hdata["skipped"] > 0 or hdata["open_today"] > 0:
            log = logs_map.get((hid, target_date))
            habit_rows.append(
                {
                    "title": hdata["habit"].title,
                    "status": log.status if log else ("open" if hdata["open_today"] else "missed"),
                    "note": log.note if log else None,
                }
            )

    tasks = list(
        db.session.scalars(
            select(DailyTask).where(
                DailyTask.user_id == user.id,
                DailyTask.scheduled_date == target_date,
            )
        ).all()
    )
    focus_rows = list(
        db.session.scalars(
            select(FocusSession).where(
                FocusSession.user_id == user.id,
                FocusSession.session_date == target_date,
            )
        ).all()
    )
    commitments = list(
        db.session.scalars(
            select(PersonalCommitment).where(
                PersonalCommitment.user_id == user.id,
                PersonalCommitment.due_date == target_date,
            )
        ).all()
    )
    reflection = db.session.scalar(
        select(DailyReflection).where(
            DailyReflection.user_id == user.id,
            DailyReflection.reflection_date == target_date,
        )
    )

    return {
        "date": target_date.isoformat(),
        "date_label": target_date.strftime("%A, %B %d, %Y"),
        "habits": habit_rows,
        "tasks": [{"title": t.title, "status": t.status, "priority": t.priority} for t in tasks],
        "focus_sessions": [
            {
                "actual_minutes": s.actual_minutes,
                "status": s.status,
                "intention_note": s.intention_note,
                "local_time": to_local_datetime(s.started_at, user.timezone).strftime("%H:%M"),
            }
            for s in focus_rows
        ],
        "commitments": [{"title": c.title, "status": c.status} for c in commitments],
        "reflection": (
            {
                "acted_on_priorities": reflection.acted_on_priorities,
                "what_i_learned": reflection.what_i_learned,
                "tomorrow_improvement": reflection.tomorrow_improvement,
            }
            if reflection
            else None
        ),
    }
