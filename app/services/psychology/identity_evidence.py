"""Feature 1: Identity Evidence service aggregating real behavioral proof per identity."""

from __future__ import annotations

from sqlalchemy import select

from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.habit import Habit, HabitLog
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.psychology import DiscomfortChallenge


def build_identity_evidence_feed(
    user_id: int,
    *,
    identity_id: int | None = None,
    limit: int = 60,
) -> dict:
    """Aggregate behavioral evidence across habits, commitments, challenges, and mastery entries."""
    identities = list(
        db.session.scalars(
            select(Identity)
            .where(Identity.user_id == user_id)
            .order_by(Identity.is_active.desc(), Identity.name.asc())
        ).all()
    )
    identities_by_id = {i.id: i for i in identities}

    items: list[dict] = []

    # 1. Completed / 2-min-win Habit Logs whose habit is linked to an identity
    habit_stmt = (
        select(HabitLog, Habit)
        .join(Habit, HabitLog.habit_id == Habit.id)
        .where(
            HabitLog.user_id == user_id,
            Habit.identity_id.is_not(None),
            HabitLog.status.in_(("completed", "minimum_version")),
        )
    )
    if identity_id:
        habit_stmt = habit_stmt.where(Habit.identity_id == identity_id)

    for log, habit in db.session.execute(habit_stmt).all():
        identity = identities_by_id.get(habit.identity_id)
        if not identity:
            continue
        detail = (
            f"2-minute version: {log.minimum_version_snapshot}"
            if log.status == "minimum_version"
            else f"Completed ({log.target_snapshot_display})"
        )
        items.append(
            {
                "evidence_date": log.log_date,
                "sort_ts": log.completed_at or log.updated_at,
                "source_label": "Habit Practice",
                "source_kind": "habit",
                "title": habit.title,
                "detail": detail,
                "note": log.note,
                "identity": identity,
            }
        )

    # 2. Fulfilled Commitments linked to an identity
    comm_stmt = select(PersonalCommitment).where(
        PersonalCommitment.user_id == user_id,
        PersonalCommitment.status == "fulfilled",
        PersonalCommitment.identity_id.is_not(None),
    )
    if identity_id:
        comm_stmt = comm_stmt.where(PersonalCommitment.identity_id == identity_id)

    for comm in db.session.scalars(comm_stmt).all():
        identity = identities_by_id.get(comm.identity_id)
        if not identity:
            continue
        ev_date = comm.resolved_at.date() if comm.resolved_at else comm.due_date
        items.append(
            {
                "evidence_date": ev_date,
                "sort_ts": comm.resolved_at or comm.updated_at,
                "source_label": "Fulfilled Commitment",
                "source_kind": "commitment",
                "title": comm.title,
                "detail": f"Expected result met: {comm.success_criteria}",
                "note": comm.outcome_note,
                "identity": identity,
            }
        )

    # 3. Completed Discomfort Challenges linked to an identity
    chal_stmt = select(DiscomfortChallenge).where(
        DiscomfortChallenge.user_id == user_id,
        DiscomfortChallenge.status.in_(("completed", "modified")),
        DiscomfortChallenge.identity_id.is_not(None),
    )
    if identity_id:
        chal_stmt = chal_stmt.where(DiscomfortChallenge.identity_id == identity_id)

    for chal in db.session.scalars(chal_stmt).all():
        identity = identities_by_id.get(chal.identity_id)
        if not identity:
            continue
        items.append(
            {
                "evidence_date": chal.planned_date,
                "sort_ts": chal.completed_at or chal.updated_at,
                "source_label": "Discomfort Challenge",
                "source_kind": "challenge",
                "title": chal.title,
                "detail": "Acted on priorities despite resistance",
                "note": chal.reflection_after,
                "identity": identity,
            }
        )

    # 4. Manual & Recovery MasteryEvidence entries (avoid duplicating direct habit/commitment entries)
    ev_stmt = select(MasteryEvidence).where(
        MasteryEvidence.user_id == user_id,
        MasteryEvidence.source_type.in_(("manual", "recovery", "reflection", "focus_session")),
    )
    if identity_id:
        ev_stmt = ev_stmt.where(MasteryEvidence.identity_id == identity_id)

    for ev in db.session.scalars(ev_stmt).all():
        identity = identities_by_id.get(ev.identity_id)
        if not identity:
            continue
        items.append(
            {
                "evidence_date": ev.evidence_date,
                "sort_ts": ev.created_at,
                "source_label": "Recorded Proof" if ev.source_type == "manual" else "Recovery Action",
                "source_kind": ev.source_type,
                "title": ev.summary,
                "detail": "Direct evidence entry",
                "note": ev.note,
                "identity": identity,
            }
        )

    items.sort(key=lambda row: (row["evidence_date"], row["sort_ts"]), reverse=True)

    counts_by_identity: dict[int, int] = {i.id: 0 for i in identities}
    for row in items:
        iid = row["identity"].id
        counts_by_identity[iid] = counts_by_identity.get(iid, 0) + 1

    return {
        "identities": identities,
        "selected_identity_id": identity_id,
        "items": items[:limit],
        "total_items": len(items),
        "counts_by_identity": counts_by_identity,
    }
