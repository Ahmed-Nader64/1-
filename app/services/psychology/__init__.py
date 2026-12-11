"""Modular Psychological Development Engine registry and shared validation helpers.

Each module is implemented as an independent behavioral support tool (never a clinical
or diagnostic instrument) and registered in REGISTERED_MODULES so new tools can be
plugged in cleanly.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from app.extensions import db
from app.models.commitment import PersonalCommitment
from app.models.habit import Habit
from app.models.identity import Identity


class PsychologyServiceError(ValueError):
    """Raised when a psychological support record violates domain rules."""


class PsychologyNotFoundError(LookupError):
    """Raised when a requested record or linked entity does not exist for the user."""


@dataclass(frozen=True)
class PsychologyModule:
    """Metadata descriptor for a pluggable FORGE behavioral support module."""

    slug: str
    title: str
    framework: str
    description: str
    endpoint: str
    icon: str


REGISTERED_MODULES: tuple[PsychologyModule, ...] = (
    PsychologyModule(
        slug="identity_evidence",
        title="Identity Evidence",
        framework="Identity-Based Motivation",
        description="Connect completed habits, kept promises, and actions to the identities they reinforce.",
        endpoint="psychology.evidence_view",
        icon="bi-person-check",
    ),
    PsychologyModule(
        slug="self_efficacy",
        title="Self-Efficacy & Growth",
        framework="Bandura Self-Efficacy Theory",
        description="Record achievements, reflect on difficult tasks, and compare past vs. current consistency.",
        endpoint="psychology.self_efficacy_view",
        icon="bi-graph-up-arrow",
    ),
    PsychologyModule(
        slug="implementation_intentions",
        title="Implementation Intentions",
        framework="Gollwitzer If-Then Planning",
        description="Define concrete 'When X occurs, I will do Y' plans with location, time, and fallback.",
        endpoint="psychology.intentions_view",
        icon="bi-signpost-split",
    ),
    PsychologyModule(
        slug="discomfort_challenges",
        title="Discomfort Challenges",
        framework="Self-Regulation & Prioritization",
        description="Optional challenges to practice acting on priorities despite temporary resistance—within healthy limits.",
        endpoint="psychology.challenges_view",
        icon="bi-compass",
    ),
    PsychologyModule(
        slug="daily_reflection",
        title="Daily Reflection",
        framework="Metacognition & Self-Regulation",
        description="End-of-day prompts examining priorities, resistance, self-learning, and tomorrow's adjustment.",
        endpoint="psychology.reflection_view",
        icon="bi-journal-text",
    ),
    PsychologyModule(
        slug="motivation_support",
        title="Motivation Support",
        framework="Self-Determination Theory",
        description="Strengthen autonomy, competence, and meaningful personal goals without guilt or streak pressure.",
        endpoint="psychology.motivation_view",
        icon="bi-compass-fill",
    ),
)


def clean_optional_text(value: str | None) -> str | None:
    """Trim optional string inputs to None when blank."""
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


def validate_optional_links(
    user_id: int,
    *,
    identity_id: int | None = None,
    habit_id: int | None = None,
    commitment_id: int | None = None,
) -> tuple[int | None, int | None, int | None]:
    """Verify user ownership for optional linked Identity, Habit, and PersonalCommitment."""
    res_identity: int | None = None
    if identity_id:
        identity = db.session.scalar(
            select(Identity).where(Identity.id == identity_id, Identity.user_id == user_id)
        )
        if identity is None:
            raise PsychologyNotFoundError("Selected identity was not found.")
        res_identity = identity.id

    res_habit: int | None = None
    if habit_id:
        habit = db.session.scalar(
            select(Habit).where(Habit.id == habit_id, Habit.user_id == user_id)
        )
        if habit is None:
            raise PsychologyNotFoundError("Selected habit was not found.")
        res_habit = habit.id

    res_commitment: int | None = None
    if commitment_id:
        comm = db.session.scalar(
            select(PersonalCommitment).where(
                PersonalCommitment.id == commitment_id,
                PersonalCommitment.user_id == user_id,
            )
        )
        if comm is None:
            raise PsychologyNotFoundError("Selected commitment was not found.")
        res_commitment = comm.id

    return res_identity, res_habit, res_commitment
