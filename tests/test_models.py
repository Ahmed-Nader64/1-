"""Tests for initial SQLAlchemy models and relationships."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.habit import Habit
from app.models.identity import Identity
from app.models.mastery_evidence import MasteryEvidence
from app.models.onboarding import OnboardingProfile
from app.models.user import User


def test_user_password_hashing(app):
    user = User(email="builder@example.com", display_name="Builder")
    user.set_password("StrongPassword123!")

    assert user.password_hash != "StrongPassword123!"
    assert user.check_password("StrongPassword123!") is True
    assert user.check_password("wrong-password") is False


def test_user_identity_relationship_and_cascade(app):
    user = User(email="writer@example.com", display_name="Writer")
    user.set_password("StrongPassword123!")
    identity = Identity(
        user=user,
        name="Consistent Writer",
        statement="I am someone who writes clearly every day.",
        why_it_matters="Clarity of thought.",
        who_it_serves="My readers and team.",
    )
    db.session.add(user)
    db.session.commit()

    assert len(user.identities) == 1
    assert user.identities[0].name == "Consistent Writer"
    assert identity.user.id == user.id

    db.session.delete(user)
    db.session.commit()
    assert db.session.query(Identity).count() == 0


def test_user_email_must_be_unique(app):
    u1 = User(email="dup@example.com", display_name="One")
    u1.set_password("StrongPassword123!")
    u2 = User(email="dup@example.com", display_name="Two")
    u2.set_password("StrongPassword123!")

    db.session.add(u1)
    db.session.commit()
    db.session.add(u2)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_identity_habit_evidence_and_onboarding_relationships(app):
    user = User(email="relations@example.com", display_name="Relations")
    user.set_password("StrongPassword123!")
    db.session.add(user)
    db.session.flush()

    profile = OnboardingProfile(
        user_id=user.id,
        development_areas=["learning_reading"],
        current_challenges=["over_scoping"],
        initial_priorities=["Read 10 pages nightly"],
    )
    identity = Identity(
        user_id=user.id,
        name="I am a consistent reader.",
        description="I read daily with curiosity.",
        why_it_matters="Expands thinking.",
        category="reading_thinking",
        supporting_behaviors="Read 10 pages\nKeep book on desk",
    )
    db.session.add_all([profile, identity])
    db.session.flush()

    habit = Habit(
        user_id=user.id,
        identity_id=identity.id,
        title="Evening reading",
        minimum_version="Read 1 page",
    )
    db.session.add(habit)
    db.session.flush()

    evidence = MasteryEvidence(
        user_id=user.id,
        identity_id=identity.id,
        habit_id=habit.id,
        evidence_date=date(2026, 12, 11),
        source_type="manual",
        summary="Read 12 pages before bed despite feeling tired.",
    )
    db.session.add(evidence)
    db.session.commit()

    assert identity.behavior_list == ["Read 10 pages", "Keep book on desk"]
    assert len(identity.habits) == 1
    assert len(identity.evidence_entries) == 1
    assert user.onboarding_profile.initial_priorities == ["Read 10 pages nightly"]

    # Deleting identity sets habit.identity_id to NULL rather than deleting the habit
    db.session.delete(identity)
    db.session.commit()
    db.session.refresh(habit)
    assert habit.identity_id is None
    assert db.session.query(MasteryEvidence).count() == 0
