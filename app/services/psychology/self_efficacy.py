"""Feature 2: Self-Efficacy service (achievements, difficult tasks, and past-vs-current comparison)."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app.domain.constants import SELF_EFFICACY_RECORD_TYPES
from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.habit import HabitLog
from app.models.mastery_evidence import MasteryEvidence
from app.models.psychology import SelfEfficacyRecord
from app.services.psychology import (
    PsychologyNotFoundError,
    PsychologyServiceError,
    clean_optional_text,
    validate_optional_links,
)


def list_efficacy_records(
    user_id: int,
    *,
    record_type: str | None = None,
    limit: int = 50,
) -> list[SelfEfficacyRecord]:
    """List a user's self-efficacy records ordered newest first."""
    stmt = select(SelfEfficacyRecord).where(SelfEfficacyRecord.user_id == user_id)
    if record_type and record_type in SELF_EFFICACY_RECORD_TYPES:
        stmt = stmt.where(SelfEfficacyRecord.record_type == record_type)
    stmt = stmt.order_by(SelfEfficacyRecord.record_date.desc(), SelfEfficacyRecord.id.desc()).limit(limit)
    return list(db.session.scalars(stmt).all())


def create_efficacy_record(
    user_id: int,
    *,
    title: str,
    record_date: date,
    record_type: str = "achievement",
    difficulty_faced: int | None = None,
    what_helped: str | None = None,
    ability_growth_note: str | None = None,
    identity_id: int | None = None,
    habit_id: int | None = None,
    commitment_id: int | None = None,
    also_add_identity_evidence: bool = True,
) -> SelfEfficacyRecord:
    """Record an achievement, difficult task completed, or skill growth reflection."""
    cleaned_title = (title or "").strip()
    if len(cleaned_title) < 3:
        raise PsychologyServiceError("Title must be at least 3 characters.")
    if record_type not in SELF_EFFICACY_RECORD_TYPES:
        raise PsychologyServiceError("Invalid self-efficacy record type.")

    diff_val: int | None = None
    if difficulty_faced is not None:
        diff_val = int(difficulty_faced)
        if not (1 <= diff_val <= 5):
            raise PsychologyServiceError("Difficulty faced must be between 1 and 5.")

    res_id, res_habit, res_comm = validate_optional_links(
        user_id,
        identity_id=identity_id,
        habit_id=habit_id,
        commitment_id=commitment_id,
    )

    record = SelfEfficacyRecord(
        user_id=user_id,
        identity_id=res_id,
        habit_id=res_habit,
        commitment_id=res_comm,
        record_date=record_date,
        record_type=record_type,
        title=cleaned_title[:160],
        difficulty_faced=diff_val,
        what_helped=clean_optional_text(what_helped),
        ability_growth_note=clean_optional_text(ability_growth_note),
    )
    db.session.add(record)

    if also_add_identity_evidence and res_id is not None:
        db.session.add(
            MasteryEvidence(
                user_id=user_id,
                identity_id=res_id,
                habit_id=res_habit,
                commitment_id=res_comm,
                evidence_date=record_date,
                source_type="manual",
                summary=cleaned_title[:280],
                note=clean_optional_text(ability_growth_note) or clean_optional_text(what_helped),
            )
        )

    db.session.commit()
    return record


def delete_efficacy_record(user_id: int, record_id: int) -> None:
    """Delete a user-owned self-efficacy record."""
    record = db.session.scalar(
        select(SelfEfficacyRecord).where(
            SelfEfficacyRecord.id == record_id,
            SelfEfficacyRecord.user_id == user_id,
        )
    )
    if record is None:
        raise PsychologyNotFoundError("Self-efficacy record not found.")
    db.session.delete(record)
    db.session.commit()


def _window_metrics(user_id: int, start_date: date, end_date: date) -> dict:
    logs = list(
        db.session.scalars(
            select(HabitLog).where(
                HabitLog.user_id == user_id,
                HabitLog.log_date >= start_date,
                HabitLog.log_date <= end_date,
            )
        ).all()
    )
    show_ups = sum(1 for row in logs if row.status in ("completed", "minimum_version"))
    difficult_logs = sum(
        1
        for row in logs
        if row.status in ("completed", "minimum_version")
        and row.experienced_difficulty is not None
        and row.experienced_difficulty >= 4
    )
    diffs = [row.experienced_difficulty for row in logs if row.experienced_difficulty is not None]
    avg_diff = round(sum(diffs) / len(diffs), 1) if diffs else None

    fulfilled_comms = db.session.scalars(
        select(PersonalCommitment).where(
            PersonalCommitment.user_id == user_id,
            PersonalCommitment.status == "fulfilled",
            PersonalCommitment.due_date >= start_date,
            PersonalCommitment.due_date <= end_date,
        )
    ).all()

    efficacy_entries = db.session.scalars(
        select(SelfEfficacyRecord).where(
            SelfEfficacyRecord.user_id == user_id,
            SelfEfficacyRecord.record_date >= start_date,
            SelfEfficacyRecord.record_date <= end_date,
        )
    ).all()
    difficult_records = sum(
        1
        for r in efficacy_entries
        if r.record_type == "difficult_task"
        or (r.difficulty_faced is not None and r.difficulty_faced >= 4)
    )

    return {
        "start_date": start_date,
        "end_date": end_date,
        "habit_show_ups": show_ups,
        "fulfilled_commitments": len(fulfilled_comms),
        "difficult_tasks_completed": difficult_logs + difficult_records,
        "efficacy_entries_count": len(efficacy_entries),
        "avg_experienced_difficulty": avg_diff,
    }


def compare_past_vs_current_performance(
    user_id: int,
    *,
    window_days: int = 14,
    reference_date: date,
) -> dict:
    """Compare behavioral mastery indicators between the current and previous N-day windows."""
    cur_start = reference_date - timedelta(days=window_days - 1)
    prev_end = cur_start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=window_days - 1)

    current = _window_metrics(user_id, cur_start, reference_date)
    previous = _window_metrics(user_id, prev_start, prev_end)

    deltas = {
        "habit_show_ups": current["habit_show_ups"] - previous["habit_show_ups"],
        "fulfilled_commitments": current["fulfilled_commitments"] - previous["fulfilled_commitments"],
        "difficult_tasks_completed": (
            current["difficult_tasks_completed"] - previous["difficult_tasks_completed"]
        ),
        "efficacy_entries_count": current["efficacy_entries_count"] - previous["efficacy_entries_count"],
    }

    observations: list[str] = []
    if deltas["habit_show_ups"] > 0:
        observations.append(
            f"You logged {deltas['habit_show_ups']} more habit show-ups in the last {window_days} days than in the previous {window_days} days."
        )
    if deltas["fulfilled_commitments"] > 0:
        observations.append(
            f"You fulfilled {deltas['fulfilled_commitments']} more personal commitments compared to the prior period."
        )
    if current["difficult_tasks_completed"] > 0:
        observations.append(
            f"You completed {current['difficult_tasks_completed']} demanding or difficult task(s) in the current window—proof of capability under resistance."
        )
    if not observations:
        observations.append(
            "Keep recording small wins and completed challenges so your progress comparison reflects your real effort over time."
        )

    return {
        "window_days": window_days,
        "current": current,
        "previous": previous,
        "deltas": deltas,
        "observations": observations,
    }
