"""Privacy-preserving Behavioral Evidence Snapshot, Grounded Weekly Review & Coach Engine.

Strictly separates:
- Verifiable observations from user-authorized database records
- Tentative behavioral hypotheses (never presented as diagnostic truth)
- Realistic, small, non-authoritarian recommendations and reflective prompts
"""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.domain.constants import (
    AI_DATA_SCOPE_SLUGS,
    FOCUS_WORK_TYPES,
    GOAL_HORIZON_SHORT_LABELS,
    OBSTACLE_TAG_LABELS,
)
from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.focus_session import FocusSession
from app.models.goal import Goal
from app.models.habit import Habit, HabitLog
from app.models.knowledge import LearningRecord
from app.models.psychology import DailyReflection
from app.models.task import DailyTask
from app.models.user import User
from app.services.analytics_service import (
    WEEKDAY_NAMES,
    _commitment_metrics_in_range,
    _evaluate_focus_in_range,
    _evaluate_habits_in_range,
    _evaluate_tasks_in_range,
)
from app.services.timezone_service import local_now

logger = logging.getLogger(__name__)

_CLINICAL_DIAGNOSIS_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(diagnos(e|is|tic)|do i have|have i got)\b.*\b(adhd|add|depression|depressive|bipolar|anxiety|ocd|ptsd|autis[mt]|borderline|disorder|mental illness|burnout syndrome)\b", re.I),
    re.compile(r"\b(am i|do i suffer from)\b.*\b(depressed|clinically|adhd|bipolar|ocd|ptsd|autistic|mentally ill|disordered)\b", re.I),
    re.compile(r"\b(prescribe|medication|antidepressant|stimulant|psychiatric|therapy plan|treat my)\b", re.I),
)


def normalize_authorized_scopes(scopes: list[str] | tuple[str, ...] | None) -> list[str]:
    """Validate and deduplicate requested data scopes in canonical order."""
    if not scopes:
        return []
    requested = {str(s).strip() for s in scopes if str(s).strip()}
    return [slug for slug in AI_DATA_SCOPE_SLUGS if slug in requested]


def is_clinical_diagnosis_request(question: str) -> bool:
    """Detect clinical/medical diagnostic or treatment queries outside FORGE's scope."""
    text = (question or "").strip()
    return any(pattern.search(text) for pattern in _CLINICAL_DIAGNOSIS_PATTERNS)


def classify_coach_intent(question: str) -> str:
    """Classify a coaching question into a behavioral topic or diagnostic boundary."""
    if is_clinical_diagnosis_request(question):
        return "diagnostic_boundary"

    lower = (question or "").lower()
    if any(k in lower for k in ("improv", "better", "progress", "strongest", "gained")):
        return "improving_habits"
    if any(k in lower for k in ("too many", "overload", "overwhelmed", "overcommit", "capacity", "scheduling too")):
        return "overload"
    if any(k in lower for k in ("priorit", "focus next", "next week", "most important")):
        return "priorities"
    if any(k in lower for k in ("study", "learn", "reading", "pomodoro", "focus routine", "deep work")):
        return "study_routine"
    if any(k in lower for k in ("consisten", "struggl", "miss", "fail", "stuck", "slip", "drop", "why")):
        return "consistency"
    return "general"


def build_authorized_evidence_snapshot(
    user: User,
    *,
    start_date: date,
    end_date: date,
    authorized_scopes: list[str],
    now_utc: datetime | None = None,
) -> dict:
    """Assemble a PII-free JSON behavioral snapshot strictly from authorized scopes.

    Never reads or embeds user email, display_name, or any unauthorized table/notes.
    """
    scopes = normalize_authorized_scopes(authorized_scopes)
    scope_set = set(scopes)
    today_local = local_now(user.timezone, now_utc=now_utc).date()

    span_days = max(1, (end_date - start_date).days + 1)
    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=span_days - 1)

    snapshot: dict = {
        "window": {
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "previous_start_date": prev_start.isoformat(),
            "previous_end_date": prev_end.isoformat(),
            "span_days": span_days,
            "local_today": today_local.isoformat(),
        },
        "authorized_scopes": scopes,
    }

    habit_eval_cur: dict | None = None
    commitments_rows: list[PersonalCommitment] | None = None
    focus_rows: list[FocusSession] | None = None

    # 1. Habits scope
    if "habits" in scope_set:
        habits = list(
            db.session.scalars(select(Habit).where(Habit.user_id == user.id)).all()
        )
        logs = list(
            db.session.scalars(
                select(HabitLog).where(
                    HabitLog.user_id == user.id,
                    HabitLog.log_date >= prev_start,
                    HabitLog.log_date <= end_date,
                )
            ).all()
        )
        logs_map = {(l.habit_id, l.log_date): l for l in logs}
        habit_eval_cur = _evaluate_habits_in_range(
            habits, logs_map, start_date=start_date, end_date=end_date, local_today=today_local
        )
        habit_eval_prev = _evaluate_habits_in_range(
            habits, logs_map, start_date=prev_start, end_date=prev_end, local_today=today_local
        )

        improving = []
        declining = []
        struggling = []
        for h_id, cur_stats in habit_eval_cur["by_habit"].items():
            prev_stats = habit_eval_prev["by_habit"].get(h_id, {})
            cur_rate = cur_stats["rate_pct"]
            prev_rate = prev_stats.get("rate_pct")
            title = cur_stats["habit"].title
            entry = {
                "title": title,
                "category": cur_stats["habit"].category,
                "eligible": cur_stats["eligible_total"],
                "show_ups": cur_stats["show_ups"],
                "minimum_version": cur_stats["minimum_version"],
                "missed": cur_stats["missed"],
                "rate_pct": cur_rate,
                "prev_rate_pct": prev_rate,
            }
            if cur_rate is not None and prev_rate is not None:
                delta = cur_rate - prev_rate
                if delta >= 10:
                    improving.append({**entry, "delta_pct": delta})
                elif delta <= -10:
                    declining.append({**entry, "delta_pct": delta})
            elif cur_rate is not None and cur_rate >= 70 and cur_stats["show_ups"] >= 2:
                improving.append({**entry, "delta_pct": None})

            if cur_stats["missed"] >= 2 or (cur_rate is not None and cur_rate < 60):
                struggling.append(entry)

        improving.sort(key=lambda x: ((x["delta_pct"] or 0), x["rate_pct"] or 0), reverse=True)
        declining.sort(key=lambda x: (x["delta_pct"] or 0))
        struggling.sort(key=lambda x: (-x["missed"], x["rate_pct"] or 0))

        weakest_days = []
        for wd in range(7):
            wdata = habit_eval_cur["by_weekday"][wd]
            if wdata["eligible"] > 0:
                weakest_days.append(
                    {
                        "weekday": WEEKDAY_NAMES[wd],
                        "rate_pct": round((wdata["show_ups"] / wdata["eligible"]) * 100),
                        "eligible": wdata["eligible"],
                    }
                )
        weakest_days.sort(key=lambda x: x["rate_pct"])

        active_habit_count = sum(1 for h in habits if h.status == "active")
        snapshot["habits"] = {
            "active_count": active_habit_count,
            "show_ups": habit_eval_cur["show_ups"],
            "completed": habit_eval_cur["completed"],
            "minimum_version": habit_eval_cur["minimum_version"],
            "missed": habit_eval_cur["missed"],
            "skipped": habit_eval_cur["skipped"],
            "eligible_total": habit_eval_cur["eligible_total"],
            "rate_pct": habit_eval_cur["rate_pct"],
            "prev_rate_pct": habit_eval_prev["rate_pct"],
            "improving": improving[:5],
            "declining": declining[:5],
            "struggling": struggling[:5],
            "weakest_weekdays": weakest_days[:3],
        }

    # 2. Commitments scope
    if "commitments" in scope_set:
        commitments_rows = list(
            db.session.scalars(
                select(PersonalCommitment)
                .where(
                    PersonalCommitment.user_id == user.id,
                    PersonalCommitment.due_date >= prev_start,
                    PersonalCommitment.due_date <= end_date + timedelta(days=7),
                )
                .order_by(PersonalCommitment.due_date.asc())
            ).all()
        )
        cur_comm = _commitment_metrics_in_range(
            commitments_rows, start_date=start_date, end_date=end_date, local_today=today_local
        )
        prev_comm = _commitment_metrics_in_range(
            commitments_rows, start_date=prev_start, end_date=prev_end, local_today=today_local
        )
        fulfilled_titles = [
            c.title
            for c in commitments_rows
            if start_date <= c.due_date <= min(end_date, today_local) and c.status == "fulfilled"
        ]
        missed_items = [
            {
                "title": c.title,
                "due_date": c.due_date.isoformat(),
                "obstacle": OBSTACLE_TAG_LABELS.get(c.obstacle_tag, c.obstacle_tag) if c.obstacle_tag else None,
                "has_recovery": c.recovery is not None,
                "was_unrealistic": bool(c.recovery.was_unrealistic) if c.recovery else False,
            }
            for c in commitments_rows
            if start_date <= c.due_date <= min(end_date, today_local)
            and c.status == "missed"
            and not c.is_legitimate_exception
        ]
        upcoming_open = [
            {"title": c.title, "due_date": c.due_date.isoformat()}
            for c in commitments_rows
            if c.status == "active" and today_local <= c.due_date <= end_date + timedelta(days=7)
        ][:5]

        snapshot["commitments"] = {
            "fulfilled": cur_comm["fulfilled"],
            "missed": cur_comm["missed"],
            "excluded_count": cur_comm["excluded_count"],
            "eligible": cur_comm["eligible"],
            "rate_pct": cur_comm["rate_pct"],
            "prev_rate_pct": prev_comm["rate_pct"],
            "fulfilled_titles": fulfilled_titles[:8],
            "missed_items": missed_items[:8],
            "upcoming_open": upcoming_open,
        }

    # 3. Tasks scope
    if "tasks" in scope_set:
        all_tasks = list(
            db.session.scalars(
                select(DailyTask).where(DailyTask.user_id == user.id)
            ).all()
        )
        cur_tasks = _evaluate_tasks_in_range(all_tasks, start_date=start_date, end_date=end_date)
        prev_tasks = _evaluate_tasks_in_range(all_tasks, start_date=prev_start, end_date=prev_end)
        open_high_priority = [
            {"title": t.title, "scheduled_date": t.scheduled_date.isoformat(), "priority": t.priority}
            for t in all_tasks
            if t.status in ("pending", "in_progress") and t.scheduled_date <= end_date + timedelta(days=7)
        ][:6]
        snapshot["tasks"] = {
            **cur_tasks,
            "prev_rate_pct": prev_tasks["rate_pct"],
            "prev_completed": prev_tasks["completed"],
            "open_items": open_high_priority,
        }

    # 4. Focus scope
    if "focus" in scope_set:
        focus_rows = list(
            db.session.scalars(
                select(FocusSession).where(
                    FocusSession.user_id == user.id,
                    FocusSession.session_date >= prev_start,
                    FocusSession.session_date <= end_date,
                    FocusSession.status != "in_progress",
                )
            ).all()
        )
        cur_focus = _evaluate_focus_in_range(focus_rows, start_date=start_date, end_date=end_date)
        prev_focus = _evaluate_focus_in_range(focus_rows, start_date=prev_start, end_date=prev_end)
        cur_work = [
            s
            for s in focus_rows
            if start_date <= s.session_date <= end_date and s.session_type in FOCUS_WORK_TYPES
        ]
        interruptions = sum(s.interruption_count for s in cur_work)
        recent_intentions = [s.intention_note for s in cur_work if s.intention_note][:5]
        snapshot["focus"] = {
            **cur_focus,
            "prev_total_minutes": prev_focus["total_minutes"],
            "interruptions_total": interruptions,
            "recent_intentions": recent_intentions,
        }

    # 5. Reflections scope (strictly gated because journal entries are sensitive)
    if "reflections" in scope_set:
        reflections = list(
            db.session.scalars(
                select(DailyReflection)
                .where(
                    DailyReflection.user_id == user.id,
                    DailyReflection.reflection_date >= start_date,
                    DailyReflection.reflection_date <= end_date,
                )
                .order_by(DailyReflection.reflection_date.desc())
            ).all()
        )
        alignment_counts = Counter(r.acted_on_priorities for r in reflections)
        challenges = [r.what_challenged_me.strip() for r in reflections if r.what_challenged_me and r.what_challenged_me.strip()][:5]
        wins = [r.accomplished_despite_resistance.strip() for r in reflections if r.accomplished_despite_resistance and r.accomplished_despite_resistance.strip()][:5]
        lessons = [r.what_i_learned.strip() for r in reflections if r.what_i_learned and r.what_i_learned.strip()][:5]
        improvements = [r.tomorrow_improvement.strip() for r in reflections if r.tomorrow_improvement and r.tomorrow_improvement.strip()][:5]
        snapshot["reflections"] = {
            "count": len(reflections),
            "alignment_counts": dict(alignment_counts),
            "challenges": challenges,
            "accomplished_despite_resistance": wins,
            "lessons": lessons,
            "tomorrow_improvements": improvements,
        }

    # 6. Goals & Learning Records scope
    if "goals" in scope_set:
        goals = list(
            db.session.scalars(
                select(Goal)
                .where(Goal.user_id == user.id)
                .order_by(Goal.target_date.asc().nulls_last(), Goal.id.desc())
            ).all()
        )
        active_goals = []
        milestones_completed_in_window = []
        for g in goals:
            stats = g.milestone_stats
            next_ms = next((m.title for m in g.milestones if not m.is_completed), None)
            for m in g.milestones:
                if m.is_completed and m.completed_at and start_date <= m.completed_at.date() <= end_date:
                    milestones_completed_in_window.append(f"{g.title}: {m.title}")
            if g.status == "active":
                active_goals.append(
                    {
                        "title": g.title,
                        "horizon": GOAL_HORIZON_SHORT_LABELS.get(g.horizon, g.horizon),
                        "priority": g.priority,
                        "target_date": g.target_date.isoformat() if g.target_date else None,
                        "milestones_done": stats["completed"],
                        "milestones_total": stats["total"],
                        "progress_pct": stats["progress_pct"],
                        "next_milestone": next_ms,
                    }
                )
        learning_rows = list(
            db.session.scalars(
                select(LearningRecord)
                .where(
                    LearningRecord.user_id == user.id,
                    LearningRecord.completion_date >= start_date,
                    LearningRecord.completion_date <= end_date,
                )
                .order_by(LearningRecord.completion_date.desc())
            ).all()
        )
        snapshot["goals"] = {
            "active_count": len(active_goals),
            "active_goals": active_goals[:8],
            "milestones_completed_in_window": milestones_completed_in_window[:8],
            "learning_records_count": len(learning_rows),
            "learning_topics": [r.topic for r in learning_rows[:6]],
        }

    # 7. Obstacles scope
    if "obstacles" in scope_set:
        obstacle_counts: Counter[str] = Counter()
        h_logs = list(
            db.session.scalars(
                select(HabitLog).where(
                    HabitLog.user_id == user.id,
                    HabitLog.log_date >= start_date,
                    HabitLog.log_date <= end_date,
                    HabitLog.obstacle_tag.is_not(None),
                )
            ).all()
        )
        for l in h_logs:
            if l.obstacle_tag:
                obstacle_counts[l.obstacle_tag] += 1

        comm_obs = list(
            db.session.scalars(
                select(PersonalCommitment).where(
                    PersonalCommitment.user_id == user.id,
                    PersonalCommitment.due_date >= start_date,
                    PersonalCommitment.due_date <= end_date,
                    PersonalCommitment.obstacle_tag.is_not(None),
                )
            ).all()
        )
        for c in comm_obs:
            if c.obstacle_tag:
                obstacle_counts[c.obstacle_tag] += 1

        focus_obs = list(
            db.session.scalars(
                select(FocusSession).where(
                    FocusSession.user_id == user.id,
                    FocusSession.session_date >= start_date,
                    FocusSession.session_date <= end_date,
                    FocusSession.obstacle_tag.is_not(None),
                )
            ).all()
        )
        for f in focus_obs:
            if f.obstacle_tag:
                obstacle_counts[f.obstacle_tag] += 1

        snapshot["obstacles"] = {
            "top_obstacles": [
                {
                    "tag": tag,
                    "label": OBSTACLE_TAG_LABELS.get(tag, tag),
                    "count": cnt,
                }
                for tag, cnt in obstacle_counts.most_common(6)
            ],
            "total_tagged": sum(obstacle_counts.values()),
        }

    return snapshot


def _try_external_ai_json(
    *,
    system_prompt: str,
    user_payload: dict,
    api_url: str | None,
    api_key: str | None,
    model: str | None,
) -> dict | None:
    """Call an optional OpenAI-compatible JSON endpoint with sanitized snapshot only."""
    if not api_url or not api_key:
        return None
    body = {
        "model": model or "gpt-4o-mini",
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": json.dumps(user_payload)},
        ],
    }
    req = urllib.request.Request(
        api_url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        content = raw["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        return parsed if isinstance(parsed, dict) else None
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, ValueError, TypeError) as exc:
        logger.warning("External AI synthesis unavailable; falling back to local synthesis: %s", exc)
        return None


def _synthesize_local_weekly_review(snapshot: dict, authorized_scopes: list[str]) -> dict:
    """Deterministically generate a grounded 7-section Weekly Review from snapshot facts."""
    scopes = set(authorized_scopes)
    achievements: list[str] = []
    consistency_notes: list[str] = []
    consistency_indicators: dict[str, str] = {}
    improvements: list[str] = []
    obstacle_observations: list[str] = []
    obstacle_hypotheses: list[str] = []
    missed_commitments: list[str] = []
    pattern_observations: list[str] = []
    pattern_hypotheses: list[str] = []
    recommendations: list[str] = []

    # 1. Habits
    h = snapshot.get("habits")
    if h is not None:
        if h["eligible_total"] > 0:
            consistency_indicators["Habit Consistency"] = f"{h['rate_pct']}% ({h['show_ups']}/{h['eligible_total']} show-ups)"
            consistency_notes.append(
                f"Observed: You showed up for {h['show_ups']} of {h['eligible_total']} scheduled habit opportunities ({h['rate_pct']}%), including {h['minimum_version']} 2-minute minimum version win(s)."
            )
            if h["show_ups"] > 0:
                achievements.append(
                    f"Completed {h['show_ups']} scheduled habit session(s) ({h['completed']} full target, {h['minimum_version']} minimum version)."
                )
            if h["prev_rate_pct"] is not None:
                delta = h["rate_pct"] - h["prev_rate_pct"]
                if delta > 0:
                    improvements.append(
                        f"Habit adherence rose by +{delta} percentage points compared to the prior period ({h['prev_rate_pct']}% -> {h['rate_pct']}%)."
                    )
                elif delta < 0:
                    pattern_observations.append(
                        f"Habit adherence shifted {delta} percentage points compared to the prior period ({h['prev_rate_pct']}% -> {h['rate_pct']}%)."
                    )
            for item in h["improving"][:3]:
                delta_str = f" (+{item['delta_pct']}% vs prior period)" if item.get("delta_pct") else ""
                improvements.append(
                    f"'{item['title']}' showed strong consistency at {item['rate_pct']}% ({item['show_ups']}/{item['eligible']}){delta_str}."
                )
            if h["weakest_weekdays"] and h["weakest_weekdays"][0]["rate_pct"] < 70:
                wd = h["weakest_weekdays"][0]
                pattern_observations.append(
                    f"Lowest habit follow-through occurred on {wd['weekday']} ({wd['rate_pct']}% across {wd['eligible']} scheduled item(s))."
                )
                pattern_hypotheses.append(
                    f"Hypothesis to test: {wd['weekday']} may carry competing schedule load or weaker environmental cues; consider lighter minimum versions on {wd['weekday']}."
                )
            if h["active_count"] >= 6 and h["missed"] >= 3:
                pattern_hypotheses.append(
                    f"Hypothesis to test: With {h['active_count']} active habits and {h['missed']} misses recorded, total daily habit volume might be competing for limited attention."
                )
        else:
            consistency_indicators["Habit Consistency"] = "No eligible logs in period"
            consistency_notes.append("Observed: No scheduled habit opportunities fell inside this review window.")

    # 2. Commitments
    c = snapshot.get("commitments")
    if c is not None:
        if c["eligible"] > 0:
            consistency_indicators["Commitment Fulfillment"] = f"{c['rate_pct']}% ({c['fulfilled']}/{c['eligible']} due)"
            consistency_notes.append(
                f"Observed: Fulfilled {c['fulfilled']} of {c['eligible']} eligible commitment(s) due ({c['rate_pct']}%)."
            )
            if c["fulfilled_titles"]:
                achievements.append(
                    "Kept commitments: " + "; ".join(c["fulfilled_titles"][:4]) + "."
                )
            if c["prev_rate_pct"] is not None and c["rate_pct"] > c["prev_rate_pct"]:
                improvements.append(
                    f"Commitment follow-through improved from {c['prev_rate_pct']}% to {c['rate_pct']}%."
                )
        else:
            consistency_indicators["Commitment Fulfillment"] = "None due in period"

        if c["missed_items"]:
            for mi in c["missed_items"]:
                obs_txt = f" — tagged obstacle: {mi['obstacle']}" if mi["obstacle"] else ""
                rec_txt = " (recovery reviewed)" if mi["has_recovery"] else " (recovery pending)"
                missed_commitments.append(
                    f"'{mi['title']}' (due {mi['due_date']}){obs_txt}{rec_txt}."
                )
            if any(mi["was_unrealistic"] for mi in c["missed_items"]):
                pattern_hypotheses.append(
                    "Hypothesis to test: At least one missed commitment was flagged as over-scoped; splitting future commitments into smaller deliverables may protect reliability."
                )
        else:
            missed_commitments.append("No unexcused missed commitments were recorded in this window.")

    # 3. Tasks
    t = snapshot.get("tasks")
    if t is not None:
        if t["total"] > 0:
            consistency_indicators["Task Completion"] = f"{t['rate_pct']}% ({t['completed']}/{t['total']} tasks)"
            achievements.append(
                f"Completed {t['completed']} of {t['total']} scheduled daily task(s) ({t['rate_pct']}%)."
            )
            if t["prev_rate_pct"] is not None and t["rate_pct"] > t["prev_rate_pct"]:
                improvements.append(
                    f"Daily task completion increased from {t['prev_rate_pct']}% to {t['rate_pct']}%."
                )
            if t["rescheduled_count"] >= 3:
                pattern_observations.append(
                    f"Tasks in this period required {t['rescheduled_count']} total reschedule action(s)."
                )
                pattern_hypotheses.append(
                    "Hypothesis to test: Frequent rescheduling may reflect optimistic daily time estimates rather than low effort."
                )
        else:
            consistency_indicators["Task Completion"] = "No tasks scheduled"

    # 4. Focus Sessions
    f = snapshot.get("focus")
    if f is not None:
        consistency_indicators["Focus Work Time"] = f"{f['total_minutes']}m ({f['sessions_count']} sessions)"
        if f["total_minutes"] > 0:
            achievements.append(
                f"Logged {f['total_minutes']} minutes across {f['sessions_count']} deep focus session(s) (excluding breaks)."
            )
            if f["total_minutes"] > f["prev_total_minutes"]:
                improvements.append(
                    f"Focus work volume grew from {f['prev_total_minutes']}m to {f['total_minutes']}m."
                )
            if f["interruptions_total"] >= 3:
                pattern_observations.append(
                    f"Recorded {f['interruptions_total']} interruption(s) during work sessions."
                )
                pattern_hypotheses.append(
                    "Hypothesis to test: Silencing external notifications or shortening focus blocks (e.g., 25m Pomodoro) could lower interruption friction."
                )
        else:
            consistency_notes.append("Observed: No completed work focus sessions were logged in this period.")

    # 5. Goals & Learning
    g = snapshot.get("goals")
    if g is not None:
        if g["milestones_completed_in_window"]:
            achievements.append(
                "Goal milestones completed: " + "; ".join(g["milestones_completed_in_window"][:4]) + "."
            )
        if g["learning_records_count"] > 0:
            achievements.append(
                f"Captured {g['learning_records_count']} structured learning record(s) ({', '.join(g['learning_topics'][:3])})."
            )

    # 6. Reflections
    r = snapshot.get("reflections")
    if r is not None and r["count"] > 0:
        consistency_notes.append(
            f"Observed: Logged {r['count']} daily reflection(s) (priority alignment breakdown: {r['alignment_counts']})."
        )
        if r["accomplished_despite_resistance"]:
            achievements.append(
                f"Acted despite resistance ({len(r['accomplished_despite_resistance'])} noted instance(s)), e.g.: '{r['accomplished_despite_resistance'][0]}'."
            )
        if r["challenges"]:
            obstacle_observations.append(
                "Self-reported reflection challenge: " + r["challenges"][0]
            )

    # 7. Obstacles
    o = snapshot.get("obstacles")
    if o is not None:
        if o["top_obstacles"]:
            for obs in o["top_obstacles"][:4]:
                obstacle_observations.append(
                    f"{obs['label']} appeared {obs['count']} time(s) across authorized logs."
                )
            top_tag = o["top_obstacles"][0]["tag"]
            if top_tag == "over_scoped":
                obstacle_hypotheses.append(
                    "Hypothesis to test: Scaling targets down by 25–50% or falling back earlier to the 2-minute minimum version may preserve consistency."
                )
                recommendations.append(
                    "Pick your most frequently missed habit or commitment and shrink next week's baseline target until follow-through stabilizes."
                )
            elif top_tag == "forgot_cue":
                obstacle_hypotheses.append(
                    "Hypothesis to test: The behavior cue may not be anchored tightly enough to an existing daily routine."
                )
                recommendations.append(
                    "Pair the forgotten habit with an unmistakable daily anchor ('After X, I will do Y') or add an Implementation Intention."
                )
            elif top_tag == "environment_friction":
                obstacle_hypotheses.append(
                    "Hypothesis to test: Setup friction before starting may be costing momentum."
                )
                recommendations.append(
                    "Prepare tools and workspace the evening before so starting takes under 30 seconds."
                )
            elif top_tag in ("low_energy", "emotional_resistance"):
                obstacle_hypotheses.append(
                    "Hypothesis to test: Resistance may spike when challenging work is placed late in low-energy windows."
                )
                recommendations.append(
                    "Test shifting one priority habit earlier in the day or explicitly committing only to a 2-minute starter block."
                )
        else:
            obstacle_observations.append("No obstacle tags were recorded in this period.")

    if not achievements:
        achievements.append("No completed habits, tasks, milestones, or focus sessions were recorded in this selected window yet.")
    if not improvements:
        improvements.append("No clear upward delta vs. the prior baseline period was detected yet (often because prior-period baseline logs are still sparse).")
    if not obstacle_observations:
        if "obstacles" not in scopes:
            obstacle_observations.append("Obstacle tags were not included in the authorized data scopes for this review.")
        else:
            obstacle_observations.append("No recurring obstacle tags were observed in this window.")
    if not obstacle_hypotheses:
        obstacle_hypotheses.append("Keep logging brief obstacle tags whenever a habit or commitment slips so friction patterns become visible.")
    if not missed_commitments and "commitments" not in scopes:
        missed_commitments.append("Commitments were not included in your authorized data scopes for this review.")
    if not pattern_observations:
        pattern_observations.append("Insufficient multi-day contrast within the selected window to isolate strong weekday or load patterns.")
    if not pattern_hypotheses:
        pattern_hypotheses.append("Continue logging actual completion outcomes and obstacles consistently so next week's comparison has clearer contrast.")

    # Concrete recommendations for next week
    if g is not None and g["active_goals"]:
        high_pri = [ag for ag in g["active_goals"] if ag["priority"] == "high"] or g["active_goals"]
        lead = high_pri[0]
        if lead.get("next_milestone"):
            recommendations.append(
                f"Anchor next week around '{lead['title']}' by scheduling tasks specifically for its next milestone: '{lead['next_milestone']}'."
            )
    if h is not None and h["struggling"]:
        recommendations.append(
            f"Protect continuity on '{h['struggling'][0]['title']}' by leaning on its 2-minute minimum version on busy days instead of skipping."
        )
    if t is not None and t["rescheduled_count"] >= 3:
        recommendations.append(
            f"Cap daily must-do tasks slightly lower next week to reduce the {t['rescheduled_count']} task reschedules observed this week."
        )
    if not recommendations:
        recommendations.append(
            "Choose one realistic 2-minute habit floor and one clear priority goal milestone to test over the next 7 days."
        )

    return {
        "weekly_achievements": achievements,
        "behavioral_consistency": {
            "indicators": consistency_indicators,
            "observations": consistency_notes or ["Consistency metrics reflect only the data scopes you authorized above."],
        },
        "important_improvements": improvements,
        "recurring_obstacles": {
            "observations": obstacle_observations,
            "hypotheses": obstacle_hypotheses,
        },
        "missed_commitments": missed_commitments,
        "behavioral_patterns": {
            "observations": pattern_observations,
            "hypotheses": pattern_hypotheses,
        },
        "next_week_recommendations": {
            "recommendations": recommendations[:4],
            "reflective_prompt": "Looking at these actual numbers rather than ideal expectations, which one adjustment feels realistic enough to test next week?",
        },
    }


def synthesize_weekly_review(
    snapshot: dict,
    authorized_scopes: list[str],
    *,
    api_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[dict, str]:
    """Generate the 7-section Weekly Review using external AI if configured, else grounded local synthesis."""
    local_report = _synthesize_local_weekly_review(snapshot, authorized_scopes)

    if api_url and api_key:
        system_prompt = (
            "You are FORGE's reflective behavioral assistant. Analyze ONLY the JSON snapshot provided. "
            "Never invent activity, never diagnose psychological conditions, avoid generic pep talks, "
            "distinguish observed facts from tentative hypotheses, and keep next-week suggestions realistic. "
            "Return valid JSON matching the exact top-level schema of weekly_achievements, behavioral_consistency, "
            "important_improvements, recurring_obstacles, missed_commitments, behavioral_patterns, next_week_recommendations."
        )
        remote = _try_external_ai_json(
            system_prompt=system_prompt,
            user_payload={"snapshot": snapshot, "required_schema_example": local_report},
            api_url=api_url,
            api_key=api_key,
            model=model,
        )
        required_keys = {
            "weekly_achievements",
            "behavioral_consistency",
            "important_improvements",
            "recurring_obstacles",
            "missed_commitments",
            "behavioral_patterns",
            "next_week_recommendations",
        }
        if remote and required_keys.issubset(remote.keys()):
            return remote, "external_ai"

    return local_report, "grounded_local"


def _synthesize_local_coach_answer(
    question: str,
    intent_topic: str,
    snapshot: dict,
    authorized_scopes: list[str],
) -> dict:
    """Answer user coaching questions reflectively using only authorized database observations."""
    if intent_topic == "diagnostic_boundary":
        return {
            "summary": "FORGE is a behavioral reflection tool, not a clinical or diagnostic service, so I cannot diagnose psychological or medical conditions.",
            "boundary_notice": (
                "If you are experiencing persistent distress or wondering about a clinical condition, "
                "please consult a qualified healthcare or mental health professional."
            ),
            "observations": [
                f"Your question touches on clinical diagnosis, which sits outside what FORGE's behavioral records ({', '.join(authorized_scopes)}) can or should determine."
            ],
            "hypotheses": [
                "If useful for everyday planning, we can look strictly at observable workload, sleep-adjacent evening cues, or task rescheduling counts in your logs."
            ],
            "recommendations": [
                "Share concrete behavioral patterns with a licensed professional if you want formal assessment.",
                "In FORGE, ask about observable friction such as weekday consistency, task overload, or study block duration.",
            ],
            "reflective_questions": [
                "Would you like to inspect your recent scheduling load or obstacle tags strictly as behavioral planning data instead?"
            ],
        }

    h = snapshot.get("habits")
    c = snapshot.get("commitments")
    t = snapshot.get("tasks")
    f = snapshot.get("focus")
    g = snapshot.get("goals")
    o = snapshot.get("obstacles")
    r = snapshot.get("reflections")

    observations: list[str] = []
    hypotheses: list[str] = []
    recommendations: list[str] = []
    reflective_questions: list[str] = []
    summary = ""

    if intent_topic == "consistency":
        if h is not None and h["eligible_total"] > 0:
            observations.append(
                f"Across the lookback window, habit adherence was {h['rate_pct']}% ({h['show_ups']}/{h['eligible_total']} show-ups, {h['missed']} missed)."
            )
            if h["struggling"]:
                top_s = h["struggling"][0]
                observations.append(
                    f"Most inconsistent habit: '{top_s['title']}' ({top_s['rate_pct']}% adherence, {top_s['missed']} missed)."
                )
            if h["weakest_weekdays"]:
                wd = h["weakest_weekdays"][0]
                observations.append(
                    f"Lowest weekday follow-through occurred on {wd['weekday']} ({wd['rate_pct']}%)."
                )
        else:
            observations.append("Habits data is either unauthorized or has no eligible scheduled days in this window.")

        if o is not None and o["top_obstacles"]:
            obs_summary = ", ".join(f"{x['label']} ({x['count']}x)" for x in o["top_obstacles"][:3])
            observations.append(f"Top recorded obstacles: {obs_summary}.")
            hypotheses.append(
                f"Possible pattern to test: '{o['top_obstacles'][0]['label']}' appears repeatedly before missed items, suggesting an environmental or scoping bottleneck rather than lack of willpower."
            )
        if c is not None and c["missed"] > 0:
            observations.append(
                f"Commitments showed {c['missed']} unexcused miss(es) out of {c['eligible']} eligible."
            )

        summary = "Looking at your recorded data, inconsistency clusters around specific high-friction days and obstacle tags rather than happening uniformly."
        if h is not None and h["struggling"]:
            recommendations.append(
                f"Reduce '{h['struggling'][0]['title']}' to its 2-minute minimum version for the next 5 days until showing up feels automatic again."
            )
        if not hypotheses:
            hypotheses.append(
                "Possible pattern to test: Unlogged obstacle tags make friction harder to spot; tagging the exact obstacle on the next miss may clarify the root trigger."
            )
        if not recommendations:
            recommendations.append("Pick one habit and pair it with an existing daily anchor cue via Implementation Intentions.")
        reflective_questions.append("On the days you missed, what happened in the 15 minutes right before the habit was scheduled?")

    elif intent_topic == "improving_habits":
        if h is None:
            observations.append("Habit history was not authorized in your selected scopes.")
            summary = "Authorize 'Habit history & consistency' to inspect which habits are improving."
            recommendations.append("Re-run this question with Habit history checked.")
        elif not h["improving"]:
            observations.append(
                f"Analyzed {h['eligible_total']} habit opportunities ({h['rate_pct'] if h['rate_pct'] is not None else 'N/A'}% overall); no single habit showed a >=10% upward jump over the prior baseline yet."
            )
            summary = "No habit has separated clearly upward versus the previous baseline yet, though stable practice still builds evidence."
            hypotheses.append("Possible pattern to test: Either habits are newly created without an earlier baseline, or consistency has held steady.")
            recommendations.append("Compare individual habit trajectories inside Behavioral Analytics to inspect week-by-week movement.")
        else:
            for item in h["improving"][:4]:
                delta_txt = f", up +{item['delta_pct']}%" if item.get("delta_pct") else ""
                observations.append(
                    f"'{item['title']}': {item['rate_pct']}% adherence ({item['show_ups']}/{item['eligible']} show-ups{delta_txt})."
                )
            summary = f"{len(h['improving'])} habit(s) showed upward momentum or strong sustained adherence in your recent records."
            hypotheses.append("Possible pattern to test: Notice what cues or lower minimum versions helped these habits stick, and reuse that setup elsewhere.")
            recommendations.append(
                f"Use '{h['improving'][0]['title']}' as an anchor in a Habit Stack if you want to stabilize a newer behavior."
            )
        reflective_questions.append("What makes your most consistent habit easier to start on busy days?")

    elif intent_topic == "overload":
        active_habits = h["active_count"] if h is not None else None
        tasks_total = t["total"] if t is not None else None
        resched = t["rescheduled_count"] if t is not None else None
        comm_eligible = c["eligible"] if c is not None else None

        if h is not None:
            observations.append(f"You currently have {active_habits} active habit(s) and {h['missed']} missed habit log(s) in this window.")
        if t is not None:
            observations.append(f"Tasks in window: {t['completed']}/{tasks_total} completed ({t['rate_pct'] if t['rate_pct'] is not None else 'N/A'}%), with {resched} total reschedule(s).")
        if c is not None:
            observations.append(f"Commitments due in window: {c['fulfilled']}/{comm_eligible} fulfilled ({c['missed']} missed).")
        if o is not None and any(x["tag"] in ("over_scoped", "schedule_conflict") for x in o["top_obstacles"]):
            observations.append("Your obstacle logs include 'Target felt too big' or 'Schedule conflict'.")

        overload_signals = (
            (active_habits is not None and active_habits >= 6)
            or (resched is not None and resched >= 3)
            or (h is not None and h["missed"] >= 4)
        )
        if overload_signals:
            summary = "Your recent reschedule counts and open workload suggest your planned activity volume may be stretching your available daily bandwidth."
            hypotheses.append("Possible pattern to test: Pausing 1–2 non-urgent items temporarily may lift completion on what actually matters most.")
            recommendations.append("Pause one lower-priority active habit for 7 days and limit daily must-do tasks to 1–3 items.")
        else:
            summary = "Your recorded counts do not show strong overload signals right now, though subjective energy matters as much as raw task counts."
            hypotheses.append("Possible pattern to test: Even a moderate count can feel heavy if high-focus tasks collide in the same afternoon window.")
            recommendations.append("Review whether your tasks and habits cluster in one time block instead of spreading smoothly.")
        reflective_questions.append("If you temporarily paused one recurring obligation for a single week, which pause would create immediate breathing room?")

    elif intent_topic == "priorities":
        if g is not None and g["active_goals"]:
            sorted_goals = sorted(
                g["active_goals"],
                key=lambda x: (0 if x["priority"] == "high" else (1 if x["priority"] == "medium" else 2), x["target_date"] or "9999-99-99"),
            )
            top_g = sorted_goals[0]
            observations.append(
                f"Top active goal: '{top_g['title']}' ({top_g['horizon']}, {top_g['priority']} priority"
                + (f", milestone progress {top_g['progress_pct']}%" if top_g["progress_pct"] is not None else ", no milestones yet")
                + ")."
            )
            if top_g.get("next_milestone"):
                recommendations.append(
                    f"Break '{top_g['next_milestone']}' into 2–3 concrete daily tasks for next week."
                )
        else:
            observations.append("No active goals with milestones were found in authorized scopes.")

        if c is not None and c["upcoming_open"]:
            observations.append(
                "Upcoming commitments due soon: " + ", ".join(x["title"] for x in c["upcoming_open"][:3]) + "."
            )
            recommendations.append(f"Protect time first for your due commitment: '{c['upcoming_open'][0]['title']}'.")

        if t is not None and t["open_items"]:
            observations.append(
                f"Open scheduled tasks: {len(t['open_items'])} item(s), including '{t['open_items'][0]['title']}'."
            )

        summary = "Grounded in your active goals, upcoming commitments, and open tasks, focusing next week on 1 milestone and 1–2 existing commitments will keep effort concentrated."
        hypotheses.append("Possible pattern to test: Advancing one clear milestone beats advancing five projects by 5% each.")
        reflective_questions.append("Which single outcome next week would make everything else feel calmer or unnecessary?")

    elif intent_topic == "study_routine":
        if f is not None:
            observations.append(
                f"Work focus sessions in window: {f['sessions_count']} session(s) totaling {f['total_minutes']}m (avg {f['avg_minutes']}m/session, {f['interruptions_total']} interruption(s))."
            )
        else:
            observations.append("Focus sessions were not authorized for this query.")

        if g is not None:
            observations.append(
                f"Learning records captured in window: {g['learning_records_count']} record(s)"
                + (f" ({', '.join(g['learning_topics'][:3])})" if g["learning_topics"] else ".")
            )

        if f is not None and f["interruptions_total"] >= 2:
            hypotheses.append("Possible pattern to test: Multiple interruptions per session suggest external distractions or overly long initial focus blocks.")
            recommendations.append("Try 25-minute Pomodoro blocks with phone out of reach, then immediately capture 2 bullet takeaways in Knowledge Management.")
        elif f is not None and f["total_minutes"] == 0:
            hypotheses.append("Possible pattern to test: Starting study without a timed block makes study feel open-ended and easy to delay.")
            recommendations.append("Schedule one small 25-minute Pomodoro linked to a specific learning task and habit before opening entertainment.")
        else:
            hypotheses.append("Possible pattern to test: Linking each focus block directly to a Learning Record turns passive hours into reusable takeaways.")
            recommendations.append("End every study session by writing 1 practical application and 1 open question in Knowledge Library.")

        summary = "Your study and focus records point to tightening block boundaries, trimming interruptions, and closing each session with one concrete application note."
        reflective_questions.append("At what time of day do your study focus blocks currently produce the fewest interruptions?")

    else:
        # General reflective overview
        if h is not None and h["eligible_total"] > 0:
            observations.append(f"Habits: {h['show_ups']}/{h['eligible_total']} show-ups ({h['rate_pct']}%).")
        if c is not None and c["eligible"] > 0:
            observations.append(f"Commitments: {c['fulfilled']}/{c['eligible']} fulfilled ({c['rate_pct']}%).")
        if t is not None and t["total"] > 0:
            observations.append(f"Tasks: {t['completed']}/{t['total']} completed ({t['rate_pct']}%).")
        if f is not None:
            observations.append(f"Focus work time: {f['total_minutes']}m across {f['sessions_count']} sessions.")
        if r is not None and r["count"] > 0:
            observations.append(f"Reflections logged: {r['count']}.")
        if not observations:
            observations.append("No behavioral records were found inside the authorized scopes and lookback window yet.")

        summary = "Here is a grounded summary of what your authorized behavioral records show over this period."
        hypotheses.append("Possible pattern to test: Ask a more targeted question (like consistency, improving habits, overload, priorities, or study routine) to examine specific correlations.")
        recommendations.append("Pick one small bottleneck visible in your logs and run a 7-day experiment rather than overhauling your whole routine.")
        reflective_questions.append("What part of your recent week felt most sustainable—and what felt forced?")

    if not recommendations:
        recommendations.append("Choose one realistic small adjustment to test over the next 7 days.")
    if not reflective_questions:
        reflective_questions.append("Does this observation match what you actually experienced day to day?")

    return {
        "summary": summary,
        "boundary_notice": None,
        "observations": observations,
        "hypotheses": hypotheses,
        "recommendations": recommendations[:3],
        "reflective_questions": reflective_questions[:2],
    }


def synthesize_coach_answer(
    question: str,
    snapshot: dict,
    authorized_scopes: list[str],
    *,
    api_url: str | None = None,
    api_key: str | None = None,
    model: str | None = None,
) -> tuple[str, dict, str]:
    """Synthesize a reflective, evidence-grounded coach response."""
    intent_topic = classify_coach_intent(question)
    local_answer = _synthesize_local_coach_answer(question, intent_topic, snapshot, authorized_scopes)

    # Always preserve the non-diagnostic safety boundary locally without sending clinical queries externally
    if intent_topic == "diagnostic_boundary":
        return intent_topic, local_answer, "grounded_local"

    if api_url and api_key:
        system_prompt = (
            "You are FORGE's reflective behavioral coach, NOT a therapist or authority figure. "
            "Answer the user's question using ONLY the authorized behavioral JSON snapshot. "
            "Never invent data, never diagnose psychological conditions, avoid generic pep talks, "
            "explicitly separate 'observations' (facts from data) from 'hypotheses' (tentative patterns), "
            "and offer realistic optional 'recommendations' and 'reflective_questions'. Return JSON matching the local schema."
        )
        remote = _try_external_ai_json(
            system_prompt=system_prompt,
            user_payload={
                "question": question,
                "intent_topic": intent_topic,
                "snapshot": snapshot,
                "required_schema_example": local_answer,
            },
            api_url=api_url,
            api_key=api_key,
            model=model,
        )
        required_keys = {"summary", "observations", "hypotheses", "recommendations", "reflective_questions"}
        if remote and required_keys.issubset(remote.keys()):
            remote.setdefault("boundary_notice", None)
            return intent_topic, remote, "external_ai"

    return intent_topic, local_answer, "grounded_local"
