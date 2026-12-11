"""Feature 5: Daily Reflection service (Metacognition & Self-Regulation)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from app.domain.constants import PRIORITY_ALIGNMENT_LEVELS
from app.extensions import db
from app.models.psychology import DailyReflection, SelfEfficacyRecord
from app.services.psychology import PsychologyServiceError, clean_optional_text


def get_reflection_for_date(user_id: int, reflection_date: date) -> DailyReflection | None:
    """Return the user's DailyReflection for a specific local date, if present."""
    return db.session.scalar(
        select(DailyReflection).where(
            DailyReflection.user_id == user_id,
            DailyReflection.reflection_date == reflection_date,
        )
    )


def list_recent_reflections(user_id: int, *, limit: int = 14) -> list[DailyReflection]:
    """Return recent daily reflections ordered newest first."""
    stmt = (
        select(DailyReflection)
        .where(DailyReflection.user_id == user_id)
        .order_by(DailyReflection.reflection_date.desc(), DailyReflection.id.desc())
        .limit(limit)
    )
    return list(db.session.scalars(stmt).all())


def upsert_daily_reflection(
    user_id: int,
    *,
    reflection_date: date,
    acted_on_priorities: str = "mostly",
    priorities_note: str | None = None,
    what_challenged_me: str | None = None,
    what_i_learned: str | None = None,
    accomplished_despite_resistance: str | None = None,
    tomorrow_improvement: str | None = None,
    energy_level: int | None = None,
    autonomy_feeling: int | None = None,
    promote_resistance_win: bool = False,
) -> DailyReflection:
    """Create or update a daily metacognitive reflection for reflection_date."""
    if acted_on_priorities not in PRIORITY_ALIGNMENT_LEVELS:
        raise PsychologyServiceError("Please choose a valid priority alignment level.")

    for label, val in (("Energy level", energy_level), ("Autonomy rating", autonomy_feeling)):
        if val is not None and not (1 <= int(val) <= 5):
            raise PsychologyServiceError(f"{label} must be between 1 and 5.")

    existing = get_reflection_for_date(user_id, reflection_date)
    cleaned_resistance = clean_optional_text(accomplished_despite_resistance)

    if existing is not None:
        existing.acted_on_priorities = acted_on_priorities
        existing.priorities_note = clean_optional_text(priorities_note)
        existing.what_challenged_me = clean_optional_text(what_challenged_me)
        existing.what_i_learned = clean_optional_text(what_i_learned)
        existing.accomplished_despite_resistance = cleaned_resistance
        existing.tomorrow_improvement = clean_optional_text(tomorrow_improvement)
        existing.energy_level = int(energy_level) if energy_level is not None else None
        existing.autonomy_feeling = int(autonomy_feeling) if autonomy_feeling is not None else None
        reflection = existing
    else:
        reflection = DailyReflection(
            user_id=user_id,
            reflection_date=reflection_date,
            acted_on_priorities=acted_on_priorities,
            priorities_note=clean_optional_text(priorities_note),
            what_challenged_me=clean_optional_text(what_challenged_me),
            what_i_learned=clean_optional_text(what_i_learned),
            accomplished_despite_resistance=cleaned_resistance,
            tomorrow_improvement=clean_optional_text(tomorrow_improvement),
            energy_level=int(energy_level) if energy_level is not None else None,
            autonomy_feeling=int(autonomy_feeling) if autonomy_feeling is not None else None,
        )
        db.session.add(reflection)

    if promote_resistance_win and cleaned_resistance:
        db.session.add(
            SelfEfficacyRecord(
                user_id=user_id,
                record_date=reflection_date,
                record_type="difficult_task",
                title=cleaned_resistance[:160],
                difficulty_faced=4,
                what_helped=clean_optional_text(what_i_learned),
                ability_growth_note="Promoted from Daily Reflection.",
            )
        )

    db.session.commit()
    return reflection
