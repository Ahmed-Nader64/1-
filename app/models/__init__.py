"""Export all SQLAlchemy models so Flask-Migrate discovers metadata automatically."""

from app.models.commitment import CommitmentRecovery, PersonalCommitment
from app.models.focus_session import FocusSession
from app.models.goal import Goal, GoalMilestone, goal_habits, goal_skills
from app.models.skill import Skill, SkillAssessment
from app.models.habit import (
    Habit,
    HabitLog,
    HabitRevision,
    HabitSchedule,
    HabitStack,
)
from app.models.identity import Identity
from app.models.knowledge import LearningRecord
from app.models.mastery_evidence import MasteryEvidence
from app.models.onboarding import OnboardingProfile
from app.models.psychology import (
    DailyReflection,
    DiscomfortChallenge,
    ImplementationIntention,
    SelfEfficacyRecord,
)
from app.models.rate_limit import AuthRateLimitAttempt
from app.models.review import CoachInteraction, WeeklyReview
from app.models.task import DailyTask
from app.models.user import User

__all__ = [
    "User",
    "Identity",
    "OnboardingProfile",
    "Habit",
    "HabitSchedule",
    "HabitRevision",
    "HabitStack",
    "HabitLog",
    "MasteryEvidence",
    "Goal",
    "GoalMilestone",
    "goal_habits",
    "goal_skills",
    "Skill",
    "SkillAssessment",
    "FocusSession",
    "LearningRecord",
    "PersonalCommitment",
    "CommitmentRecovery",
    "DailyTask",
    "SelfEfficacyRecord",
    "ImplementationIntention",
    "DiscomfortChallenge",
    "DailyReflection",
    "WeeklyReview",
    "CoachInteraction",
    "AuthRateLimitAttempt",
]
