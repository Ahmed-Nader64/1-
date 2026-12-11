"""Personal Commitment, Recovery Protocol, and Self-Trust Behavioral Consistency service."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlalchemy import case, select
from sqlalchemy.orm import selectinload

from app.domain.constants import (
    COMMITMENT_FREQUENCIES,
    COMMITMENT_PERIODS,
    COMMITMENT_STATUSES,
    OBSTACLE_TAG_LABELS,
    suggest_commitment_adjustment,
)
from app.extensions import db
from app.models.base import utc_now
from app.models.commitment import CommitmentRecovery, PersonalCommitment
from app.models.goal import Goal
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.task import DailyTask
from app.utils.inputs import clean_text as _clean_text


class CommitmentServiceError(ValueError):
    """Raised when a commitment or recovery operation violates domain rules."""


class CommitmentNotFoundError(LookupError):
    """Raised when a commitment or linked entity does not exist for the user."""


def _validate_linked_entities(
    user_id: int,
    *,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    task_id: int | None = None,
) -> tuple[int | None, int | None, int | None, int | None]:
    resolved_identity: int | None = None
    if identity_id:
        identity = db.session.scalar(
            select(Identity).where(Identity.id == identity_id, Identity.user_id == user_id)
        )
        if identity is None:
            raise CommitmentNotFoundError("Selected identity was not found.")
        resolved_identity = identity.id

    resolved_goal: int | None = None
    if goal_id:
        goal = db.session.scalar(
            select(Goal).where(Goal.id == goal_id, Goal.user_id == user_id)
        )
        if goal is None:
            raise CommitmentNotFoundError("Selected goal was not found.")
        resolved_goal = goal.id

    resolved_habit: int | None = None
    if habit_id:
        habit = db.session.scalar(
            select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
        )
        if habit is None:
            raise CommitmentNotFoundError("Selected habit was not found.")
        resolved_habit = habit.id

    resolved_task: int | None = None
    if task_id:
        task = db.session.scalar(
            select(DailyTask).where(DailyTask.id == task_id, DailyTask.user_id == user_id)
        )
        if task is None:
            raise CommitmentNotFoundError("Selected task was not found.")
        resolved_task = task.id

    return resolved_identity, resolved_goal, resolved_habit, resolved_task


def list_commitments(
    user_id: int,
    *,
    view: str = "active",
    identity_id: int | None = None,
) -> list[PersonalCommitment]:
    """List commitments owned by user_id filtered by status view and optional identity."""
    stmt = (
        select(PersonalCommitment)
        .options(
            selectinload(PersonalCommitment.identity),
            selectinload(PersonalCommitment.goal),
            selectinload(PersonalCommitment.habit),
            selectinload(PersonalCommitment.task),
            selectinload(PersonalCommitment.recovery),
        )
        .where(PersonalCommitment.user_id == user_id)
    )

    if view in COMMITMENT_STATUSES:
        stmt = stmt.where(PersonalCommitment.status == view)
    elif view == "all":
        pass
    else:
        stmt = stmt.where(PersonalCommitment.status == "active")

    if identity_id:
        stmt = stmt.where(PersonalCommitment.identity_id == identity_id)

    status_rank = case(
        (PersonalCommitment.status == "active", 0),
        (PersonalCommitment.status == "missed", 1),
        (PersonalCommitment.status == "fulfilled", 2),
        (PersonalCommitment.status == "rescheduled", 3),
        (PersonalCommitment.status == "excused", 4),
        else_=5,
    )
    stmt = stmt.order_by(
        status_rank,
        PersonalCommitment.due_date.asc(),
        PersonalCommitment.created_at.desc(),
    )
    return list(db.session.scalars(stmt).all())


def count_commitments_by_status(user_id: int) -> dict[str, int]:
    """Return commitment counts grouped by lifecycle status."""
    rows = db.session.scalars(
        select(PersonalCommitment).where(PersonalCommitment.user_id == user_id)
    ).all()
    counts = {status: 0 for status in COMMITMENT_STATUSES}
    for row in rows:
        counts[row.status] = counts.get(row.status, 0) + 1
    counts["total"] = len(rows)
    return counts


def get_commitment_for_user(user_id: int, commitment_id: int) -> PersonalCommitment:
    """Fetch a single commitment strictly scoped to user_id."""
    commitment = db.session.scalar(
        select(PersonalCommitment).where(
            PersonalCommitment.id == commitment_id,
            PersonalCommitment.user_id == user_id,
        )
    )
    if commitment is None:
        raise CommitmentNotFoundError("Commitment not found.")
    return commitment


def create_commitment(
    user_id: int,
    *,
    title: str,
    success_criteria: str,
    due_date: date,
    description: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    task_id: int | None = None,
    frequency: str = "one_time",
    minimum_effort: str | None = None,
) -> PersonalCommitment:
    """Create a realistic personal commitment with clear expected results and minimum effort."""
    cleaned_title = (title or "").strip()
    cleaned_criteria = (success_criteria or "").strip()
    if len(cleaned_title) < 3:
        raise CommitmentServiceError("Commitment title must be at least 3 characters.")
    if len(cleaned_criteria) < 3:
        raise CommitmentServiceError("Please specify the expected result so follow-through is observable.")
    if frequency not in COMMITMENT_FREQUENCIES:
        raise CommitmentServiceError("Please choose a valid commitment frequency.")

    res_id, res_goal, res_habit, res_task = _validate_linked_entities(
        user_id,
        identity_id=identity_id,
        goal_id=goal_id,
        habit_id=habit_id,
        task_id=task_id,
    )

    commitment = PersonalCommitment(
        user_id=user_id,
        identity_id=res_id,
        goal_id=res_goal,
        habit_id=res_habit,
        task_id=res_task,
        title=cleaned_title[:160],
        description=_clean_text(description),
        success_criteria=cleaned_criteria[:255],
        minimum_effort=_clean_text(minimum_effort)[:240] if _clean_text(minimum_effort) else None,
        frequency=frequency,
        due_date=due_date,
        original_due_date=due_date,
        status="active",
    )
    db.session.add(commitment)
    db.session.commit()
    return commitment


def update_commitment(
    user_id: int,
    commitment_id: int,
    *,
    title: str,
    success_criteria: str,
    due_date: date,
    description: str | None = None,
    identity_id: int | None = None,
    goal_id: int | None = None,
    habit_id: int | None = None,
    task_id: int | None = None,
    frequency: str = "one_time",
    minimum_effort: str | None = None,
) -> PersonalCommitment:
    """Update an active commitment's details."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.status != "active":
        raise CommitmentServiceError("Only active commitments can be edited directly.")

    cleaned_title = (title or "").strip()
    cleaned_criteria = (success_criteria or "").strip()
    if len(cleaned_title) < 3:
        raise CommitmentServiceError("Commitment title must be at least 3 characters.")
    if len(cleaned_criteria) < 3:
        raise CommitmentServiceError("Please specify the expected result.")
    if frequency not in COMMITMENT_FREQUENCIES:
        raise CommitmentServiceError("Please choose a valid commitment frequency.")

    res_id, res_goal, res_habit, res_task = _validate_linked_entities(
        user_id,
        identity_id=identity_id,
        goal_id=goal_id,
        habit_id=habit_id,
        task_id=task_id,
    )

    commitment.title = cleaned_title[:160]
    commitment.description = _clean_text(description)
    commitment.success_criteria = cleaned_criteria[:255]
    commitment.minimum_effort = _clean_text(minimum_effort)[:240] if _clean_text(minimum_effort) else None
    commitment.frequency = frequency
    commitment.due_date = due_date
    commitment.identity_id = res_id
    commitment.goal_id = res_goal
    commitment.habit_id = res_habit
    commitment.task_id = res_task
    db.session.commit()
    return commitment


def fulfill_commitment(
    user_id: int,
    commitment_id: int,
    *,
    outcome_note: str | None = None,
    fulfillment_date: date,
    add_to_evidence: bool = True,
) -> PersonalCommitment:
    """Mark an active commitment as fulfilled and optionally record Identity MasteryEvidence."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.status != "active":
        raise CommitmentServiceError("Only active commitments can be marked fulfilled.")

    commitment.status = "fulfilled"
    commitment.resolved_at = utc_now()
    commitment.outcome_note = _clean_text(outcome_note)

    if add_to_evidence and commitment.identity_id:
        db.session.add(
            MasteryEvidence(
                user_id=user_id,
                identity_id=commitment.identity_id,
                habit_id=commitment.habit_id,
                commitment_id=commitment.id,
                evidence_date=fulfillment_date,
                source_type="commitment",
                summary=f"Fulfilled commitment: {commitment.title}"[:280],
                note=_clean_text(outcome_note),
            )
        )

    db.session.commit()
    return commitment


def reschedule_commitment(
    user_id: int,
    commitment_id: int,
    *,
    new_due_date: date,
    reason: str | None = None,
    adjusted_title: str | None = None,
    adjusted_minimum_effort: str | None = None,
    adjusted_success_criteria: str | None = None,
) -> tuple[PersonalCommitment, PersonalCommitment]:
    """Renegotiate/reschedule an active commitment transparently into a revised promise."""
    original = get_commitment_for_user(user_id, commitment_id)
    if original.status != "active":
        raise CommitmentServiceError("Only active commitments can be rescheduled.")

    original.status = "rescheduled"
    original.resolved_at = utc_now()
    original.outcome_note = _clean_text(reason) or "Rescheduled consciously before closing"

    new_title = (_clean_text(adjusted_title) or original.title)[:160]
    new_criteria = (_clean_text(adjusted_success_criteria) or original.success_criteria)[:255]
    new_min = _clean_text(adjusted_minimum_effort) or original.minimum_effort

    replacement = PersonalCommitment(
        user_id=user_id,
        identity_id=original.identity_id,
        goal_id=original.goal_id,
        habit_id=original.habit_id,
        task_id=original.task_id,
        renegotiated_from_id=original.id,
        title=new_title,
        description=original.description,
        success_criteria=new_criteria,
        minimum_effort=new_min[:240] if new_min else None,
        frequency=original.frequency,
        due_date=new_due_date,
        original_due_date=original.original_due_date,
        rescheduled_count=original.rescheduled_count + 1,
        status="active",
    )
    db.session.add(replacement)
    db.session.commit()
    return original, replacement


def cancel_commitment(
    user_id: int,
    commitment_id: int,
    *,
    reason: str | None = None,
) -> PersonalCommitment:
    """Cancel an active commitment cleanly (excluded from failure counts)."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.status != "active":
        raise CommitmentServiceError("Only active commitments can be cancelled.")

    commitment.status = "cancelled"
    commitment.resolved_at = utc_now()
    commitment.outcome_note = _clean_text(reason) or "Cancelled intentionally"
    db.session.commit()
    return commitment


def excuse_commitment(
    user_id: int,
    commitment_id: int,
    *,
    reason: str,
    obstacle_tag: str | None = None,
) -> PersonalCommitment:
    """Record a legitimate exception (illness, emergency, etc.) without counting as failure."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.status not in ("active", "missed"):
        raise CommitmentServiceError("This commitment cannot be marked as an exception.")

    cleaned_reason = (reason or "").strip()
    if len(cleaned_reason) < 3:
        raise CommitmentServiceError("Please note briefly what legitimate exception occurred.")

    cleaned_tag = _clean_text(obstacle_tag)
    if cleaned_tag and cleaned_tag not in OBSTACLE_TAG_LABELS:
        raise CommitmentServiceError("Invalid obstacle tag.")

    commitment.status = "excused"
    commitment.is_legitimate_exception = True
    commitment.resolved_at = commitment.resolved_at or utc_now()
    commitment.obstacle_tag = cleaned_tag
    commitment.miss_reason = cleaned_reason
    db.session.commit()
    return commitment


def mark_commitment_missed(
    user_id: int,
    commitment_id: int,
    *,
    miss_reason: str | None = None,
    obstacle_tag: str | None = None,
) -> PersonalCommitment:
    """Record a commitment as missed so the user can review it through the Recovery Protocol."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.status != "active":
        raise CommitmentServiceError("Only active commitments can be marked missed.")

    cleaned_tag = _clean_text(obstacle_tag)
    if cleaned_tag and cleaned_tag not in OBSTACLE_TAG_LABELS:
        raise CommitmentServiceError("Invalid obstacle tag.")

    commitment.status = "missed"
    commitment.resolved_at = utc_now()
    commitment.obstacle_tag = cleaned_tag
    commitment.miss_reason = _clean_text(miss_reason)
    db.session.commit()
    return commitment


def submit_commitment_recovery(
    user_id: int,
    commitment_id: int,
    *,
    what_happened: str,
    obstacle_tag: str,
    was_unrealistic: bool = False,
    is_legitimate_exception: bool = False,
    recovery_action: str,
    create_adjusted_commitment: bool = False,
    adjusted_title: str | None = None,
    adjusted_due_date: date | None = None,
    adjusted_minimum_effort: str | None = None,
    create_recovery_task: bool = False,
    reference_date: date,
) -> CommitmentRecovery:
    """Execute the 5-step non-punitive Recovery Protocol after a missed commitment."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.status not in ("active", "missed", "excused"):
        raise CommitmentServiceError("Recovery protocol applies to active or missed commitments.")

    cleaned_what = (what_happened or "").strip()
    cleaned_action = (recovery_action or "").strip()
    if len(cleaned_what) < 3:
        raise CommitmentServiceError("Step 1: Please briefly describe what happened.")
    if obstacle_tag not in OBSTACLE_TAG_LABELS:
        raise CommitmentServiceError("Step 2: Please select an obstacle.")
    if len(cleaned_action) < 3:
        raise CommitmentServiceError("Step 5: Please define a concrete recovery action.")

    # Step 4: Construct calm adjustment suggestion
    suggested = suggest_commitment_adjustment(
        obstacle_tag=obstacle_tag,
        was_unrealistic=bool(was_unrealistic),
        minimum_effort=commitment.minimum_effort,
    )

    # Update commitment status & reason cleanly
    if is_legitimate_exception:
        commitment.status = "excused"
        commitment.is_legitimate_exception = True
    else:
        commitment.status = "missed"
        commitment.is_legitimate_exception = False

    commitment.resolved_at = commitment.resolved_at or utc_now()
    commitment.obstacle_tag = obstacle_tag
    commitment.miss_reason = cleaned_what

    adjusted_commitment_id: int | None = None
    if create_adjusted_commitment:
        if adjusted_due_date is None:
            raise CommitmentServiceError("Please provide a due date for the adjusted commitment.")
        adj_title = (_clean_text(adjusted_title) or f"Adjusted: {commitment.title}")[:160]
        adj_min = _clean_text(adjusted_minimum_effort) or commitment.minimum_effort
        adj = PersonalCommitment(
            user_id=user_id,
            identity_id=commitment.identity_id,
            goal_id=commitment.goal_id,
            habit_id=commitment.habit_id,
            task_id=commitment.task_id,
            renegotiated_from_id=commitment.id,
            title=adj_title,
            description=commitment.description,
            success_criteria=commitment.success_criteria,
            minimum_effort=adj_min[:240] if adj_min else None,
            frequency=commitment.frequency,
            due_date=adjusted_due_date,
            original_due_date=adjusted_due_date,
            status="active",
        )
        db.session.add(adj)
        db.session.flush()
        adjusted_commitment_id = adj.id

    recovery_task_id: int | None = None
    if create_recovery_task:
        task = DailyTask(
            user_id=user_id,
            identity_id=commitment.identity_id,
            goal_id=commitment.goal_id,
            title=cleaned_action[:160],
            description=f"Recovery action from: {commitment.title}",
            priority="high",
            scheduled_date=reference_date,
            original_scheduled_date=reference_date,
            due_date=reference_date + timedelta(days=2),
            status="pending",
        )
        db.session.add(task)
        db.session.flush()
        recovery_task_id = task.id

    recovery = commitment.recovery
    if recovery is None:
        recovery = CommitmentRecovery(
            commitment_id=commitment.id,
            user_id=user_id,
            what_happened=cleaned_what,
            obstacle_tag=obstacle_tag,
            was_unrealistic=bool(was_unrealistic),
            is_legitimate_exception=bool(is_legitimate_exception),
            suggested_adjustment=suggested,
            recovery_action=cleaned_action[:280],
            adjusted_commitment_id=adjusted_commitment_id,
            recovery_task_id=recovery_task_id,
        )
        db.session.add(recovery)
    else:
        recovery.what_happened = cleaned_what
        recovery.obstacle_tag = obstacle_tag
        recovery.was_unrealistic = bool(was_unrealistic)
        recovery.is_legitimate_exception = bool(is_legitimate_exception)
        recovery.suggested_adjustment = suggested
        recovery.recovery_action = cleaned_action[:280]
        if adjusted_commitment_id is not None:
            recovery.adjusted_commitment_id = adjusted_commitment_id
        if recovery_task_id is not None:
            recovery.recovery_task_id = recovery_task_id

    db.session.commit()
    return recovery


def complete_recovery_action(
    user_id: int,
    commitment_id: int,
    *,
    completion_date: date,
) -> CommitmentRecovery:
    """Mark a recovery action completed and record recovery evidence if linked to an identity."""
    commitment = get_commitment_for_user(user_id, commitment_id)
    if commitment.recovery is None:
        raise CommitmentNotFoundError("Recovery record not found.")

    recovery = commitment.recovery
    if not recovery.recovery_completed:
        recovery.recovery_completed = True
        recovery.completed_at = utc_now()

        if recovery.recovery_task is not None and recovery.recovery_task.status != "completed":
            recovery.recovery_task.status = "completed"
            recovery.recovery_task.completed_at = utc_now()

        if commitment.identity_id:
            db.session.add(
                MasteryEvidence(
                    user_id=user_id,
                    identity_id=commitment.identity_id,
                    habit_id=commitment.habit_id,
                    commitment_id=commitment.id,
                    evidence_date=completion_date,
                    source_type="recovery",
                    summary=f"Recovery action completed: {recovery.recovery_action}"[:280],
                    note=f"Adjusted after missing '{commitment.title}'.",
                )
            )

        db.session.commit()
    return recovery


def compute_self_trust_analytics(
    user_id: int,
    *,
    period: str = "30d",
    reference_date: date,
) -> dict:
    """Compute transparent behavioral consistency indicators and historical evidence.

    Formula:
      consistency_pct = fulfilled / (fulfilled + missed_without_exception) * 100

    Explicitly excludes:
    - Cancelled commitments
    - Legitimate exceptions (status == 'excused' or is_legitimate_exception == True)
    - Rescheduled commitments (counted transparently in activity, not as failures)
    - Active commitments still open (due today or in the future)

    Note: This ratio is an operational behavioral consistency indicator—never a
    scientifically validated measurement of self-trust or personal worth.
    """
    resolved_period = period if period in COMMITMENT_PERIODS else "30d"
    if resolved_period == "14d":
        period_start: date | None = reference_date - timedelta(days=13)
    elif resolved_period == "30d":
        period_start = reference_date - timedelta(days=29)
    elif resolved_period == "90d":
        period_start = reference_date - timedelta(days=89)
    else:
        period_start = None

    all_commitments = list(
        db.session.scalars(
            select(PersonalCommitment)
            .where(PersonalCommitment.user_id == user_id)
            .order_by(PersonalCommitment.due_date.desc(), PersonalCommitment.id.desc())
        ).all()
    )

    in_period = [
        c
        for c in all_commitments
        if period_start is None or c.due_date >= period_start
    ]
    # Commitments whose due window falls up to reference_date (plus resolved early)
    due_in_period = [
        c
        for c in in_period
        if c.due_date <= reference_date or c.status != "active"
    ]

    fulfilled_items = [c for c in due_in_period if c.status == "fulfilled"]
    missed_items = [
        c for c in due_in_period
        if c.status == "missed" and not c.is_legitimate_exception
    ]
    excused_items = [
        c for c in due_in_period
        if c.status == "excused" or c.is_legitimate_exception
    ]
    cancelled_items = [c for c in due_in_period if c.status == "cancelled"]
    rescheduled_items = [c for c in due_in_period if c.status == "rescheduled"]
    overdue_open_items = [
        c for c in in_period if c.status == "active" and c.due_date < reference_date
    ]
    open_upcoming_items = [
        c for c in all_commitments if c.status == "active" and c.due_date >= reference_date
    ]

    fulfilled_count = len(fulfilled_items)
    missed_count = len(missed_items)
    eligible_count = fulfilled_count + missed_count
    consistency_pct: int | None = (
        round((fulfilled_count / eligible_count) * 100)
        if eligible_count > 0
        else None
    )

    excluded_total = len(cancelled_items) + len(excused_items) + len(rescheduled_items)
    if eligible_count > 0:
        formula_explanation = (
            f"{fulfilled_count} fulfilled ÷ {eligible_count} eligible due commitments "
            f"({fulfilled_count} fulfilled + {missed_count} missed) = {consistency_pct}%. "
            f"Excluded {excluded_total} non-failure items "
            f"({len(cancelled_items)} cancelled, {len(excused_items)} legitimate exceptions, "
            f"{len(rescheduled_items)} rescheduled)."
        )
    else:
        formula_explanation = (
            "No eligible due commitments resolved in this period yet. Cancelled commitments, "
            "legitimate exceptions, and rescheduled promises are excluded from failure counts."
        )

    # Obstacle pattern breakdown across missed/excused commitments and recoveries
    obstacle_counter: Counter[str] = Counter()
    for c in all_commitments:
        if period_start is not None and c.due_date < period_start:
            continue
        if c.obstacle_tag:
            obstacle_counter[c.obstacle_tag] += 1

    obstacle_breakdown = [
        {
            "tag": tag,
            "label": OBSTACLE_TAG_LABELS.get(tag, tag),
            "count": count,
        }
        for tag, count in obstacle_counter.most_common()
    ]

    # Historical Evidence of fulfilled commitments (all time, newest first)
    fulfilled_history = [c for c in all_commitments if c.status == "fulfilled"]
    completed_recoveries = list(
        db.session.scalars(
            select(CommitmentRecovery)
            .where(
                CommitmentRecovery.user_id == user_id,
                CommitmentRecovery.recovery_completed.is_(True),
            )
            .order_by(CommitmentRecovery.completed_at.desc(), CommitmentRecovery.id.desc())
        ).all()
    )

    # Monthly fulfilled progression (recent months)
    monthly_counts: Counter[str] = Counter()
    for c in fulfilled_history:
        ref = c.resolved_at.date() if c.resolved_at else c.due_date
        monthly_counts[ref.strftime("%Y-%m")] += 1
    monthly_progression = [
        {"month": month, "count": monthly_counts[month]}
        for month in sorted(monthly_counts.keys(), reverse=True)[:6]
    ]

    return {
        "period": resolved_period,
        "period_start": period_start,
        "reference_date": reference_date,
        "created_in_period": len(in_period),
        "fulfilled_count": fulfilled_count,
        "missed_count": missed_count,
        "excused_count": len(excused_items),
        "cancelled_count": len(cancelled_items),
        "rescheduled_count": len(rescheduled_items),
        "eligible_count": eligible_count,
        "consistency_pct": consistency_pct,
        "formula_explanation": formula_explanation,
        "overdue_open_items": overdue_open_items,
        "open_upcoming_count": len(open_upcoming_items),
        "obstacle_breakdown": obstacle_breakdown,
        "fulfilled_history": fulfilled_history,
        "completed_recoveries": completed_recoveries,
        "monthly_progression": monthly_progression,
    }
