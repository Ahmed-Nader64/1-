"""Canonical behavioral constants, enums, and curated defaults for FORGE."""

from __future__ import annotations

from wtforms.fields.choices import SelectChoice

IDENTITY_CATEGORIES: list[tuple[str, str]] = [
    ("learning", "Learning & Craft"),
    ("health_fitness", "Health & Vitality"),
    ("reading_thinking", "Reading & Thinking"),
    ("integrity_habits", "Integrity & Follow-Through"),
    ("craft_work", "Deep Work & Creation"),
    ("mindfulness", "Calm & Self-Regulation"),
    ("relationships", "Relationships & Service"),
    ("creativity", "Creative Expression"),
    ("personal_growth", "General Personal Growth"),
]

IDENTITY_CATEGORY_LABELS: dict[str, str] = dict(IDENTITY_CATEGORIES)
IDENTITY_CATEGORY_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in IDENTITY_CATEGORIES
]

IDENTITY_STATUSES: tuple[str, ...] = ("active", "evolving", "archived")
IDENTITY_STATUS_LABELS: dict[str, str] = {
    "active": "Active",
    "evolving": "Evolving",
    "archived": "Archived",
}
IDENTITY_STATUS_CHOICES: list[SelectChoice] = [
    SelectChoice("active", "Active — Practicing now"),
    SelectChoice("evolving", "Evolving — Reframing or adjusting"),
    SelectChoice("archived", "Archived — Set aside for now"),
]
IDENTITY_ACTIVE_EDIT_CHOICES: list[SelectChoice] = [
    SelectChoice("active", "Active — Practicing now"),
    SelectChoice("evolving", "Evolving — Reframing or adjusting"),
]

IDENTITY_COLORS: list[tuple[str, str, str]] = [
    ("#1E40AF", "Deep Cobalt", "cobalt"),
    ("#0F766E", "Calm Teal", "teal"),
    ("#2F855A", "Forest Sage", "sage"),
    ("#B45309", "Warm Ochre", "ochre"),
    ("#6D28D9", "Muted Indigo", "indigo"),
    ("#334155", "Slate", "slate"),
    ("#0369A1", "Steel Blue", "steel"),
    ("#9A3412", "Terracotta", "terracotta"),
]

IDENTITY_COLOR_CHOICES: list[SelectChoice] = [
    SelectChoice(hex_code, label) for hex_code, label, _ in IDENTITY_COLORS
]
IDENTITY_HEX_TO_SLUG: dict[str, str] = {
    hex_code.upper(): slug for hex_code, _, slug in IDENTITY_COLORS
}
VALID_IDENTITY_HEXES: set[str] = {hex_code.upper() for hex_code, _, _ in IDENTITY_COLORS}


def color_slug_for_hex(hex_code: str | None) -> str:
    """Map an identity accent hex code to a safe CSS class suffix."""
    if not hex_code:
        return "cobalt"
    return IDENTITY_HEX_TO_SLUG.get(hex_code.strip().upper(), "cobalt")


IDENTITY_EXAMPLES: list[dict[str, str]] = [
    {
        "title": "I am a disciplined learner.",
        "category": "learning",
        "description": "I return to deliberate study regularly, even when the topic feels challenging.",
        "reason": "Curiosity and mastery open doors and keep me growing through uncertainty.",
        "behaviors": "Study for 20 focused minutes before opening messages\nWrite a 3-sentence summary of what I learned",
    },
    {
        "title": "I am physically active.",
        "category": "health_fitness",
        "description": "I care for my energy and mobility through consistent, sustainable movement.",
        "reason": "Physical energy supports clear thinking, mood stability, and long-term health.",
        "behaviors": "Move my body for at least 10 minutes daily\nPrepare workout clothes the night before",
    },
    {
        "title": "I am a consistent reader.",
        "category": "reading_thinking",
        "description": "I protect quiet time to read thoughtfully rather than defaulting to passive scrolling.",
        "reason": "Deep reading sharpens judgment and expands how I understand the world.",
        "behaviors": "Read 10 pages after evening tea\nKeep my current book visible on my desk or nightstand",
    },
    {
        "title": "I am someone who keeps commitments.",
        "category": "integrity_habits",
        "description": "I make small, realistic promises to myself and follow through or renegotiate honestly.",
        "reason": "Self-trust grows from keeping small commitments rather than making grand plans.",
        "behaviors": "Set at most 2 daily commitments I know I can honor\nReview open promises each evening",
    },
]

DEVELOPMENT_AREAS: list[tuple[str, str, str]] = [
    ("focus_deep_work", "Focus & Deep Work", "Protecting uninterrupted attention for meaningful tasks."),
    ("health_energy", "Health & Energy", "Movement, sleep rhythm, and sustainable physical energy."),
    ("learning_reading", "Learning & Reading", "Deliberate skill building, study, and deep reading."),
    ("consistency_routines", "Daily Consistency", "Building reliable cues and lowering friction to start."),
    ("self_trust_commitments", "Self-Trust & Follow-Through", "Making realistic promises and honoring them."),
    ("emotional_regulation", "Calm & Stress Regulation", "Responding intentionally under pressure or low energy."),
    ("creative_output", "Creative Output", "Shipping writing, projects, or craft steadily."),
    ("life_organization", "Clarity & Planning", "Weekly reflection, realistic scoping, and calmer days."),
]
DEVELOPMENT_AREA_LABELS: dict[str, str] = {slug: label for slug, label, _ in DEVELOPMENT_AREAS}

COMMON_CHALLENGES: list[tuple[str, str, str]] = [
    ("over_scoping", "Taking on too much at once", "Starting with ambitious plans that collapse on busy days."),
    ("inconsistent_cues", "Forgetting or missing triggers", "No clear time, place, or anchor habit to start."),
    ("low_energy", "Low energy or mental fatigue", "Feeling depleted before the intended behavior happens."),
    ("procrastination_friction", "High startup resistance", "Tasks feel too big to begin without a 2-minute entry."),
    ("all_or_nothing", "All-or-nothing mindset", "One missed day turns into abandoning the routine."),
    ("distractions", "Digital & environment distractions", "Phone, tabs, or workspace pull attention away."),
    ("unclear_priorities", "Too many competing priorities", "Everything feels urgent, making daily focus scattered."),
]
COMMON_CHALLENGE_LABELS: dict[str, str] = {slug: label for slug, label, _ in COMMON_CHALLENGES}

HABIT_STATUSES: tuple[str, ...] = ("active", "paused", "graduated", "archived")
HABIT_STATUS_LABELS: dict[str, str] = {
    "active": "Active",
    "paused": "Paused",
    "graduated": "Graduated",
    "archived": "Archived",
}
HABIT_STATUS_CHOICES: list[SelectChoice] = [
    SelectChoice("active", "Active — Practicing now"),
    SelectChoice("paused", "Paused — Temporarily on hold"),
    SelectChoice("graduated", "Graduated — Established routine"),
    SelectChoice("archived", "Archived — Set aside"),
]

HABIT_TYPES: list[tuple[str, str]] = [
    ("completion", "Completion — Done / Not done"),
    ("duration", "Duration — Time spent (e.g., minutes)"),
    ("quantity", "Quantity — Measurable amount (e.g., pages, reps)"),
    ("frequency", "Frequency — Occurrences per day or week"),
    ("abstinence", "Abstinence — Breaking or replacing a habit"),
]
HABIT_TYPE_LABELS: dict[str, str] = {
    "completion": "Completion",
    "duration": "Duration",
    "quantity": "Quantity",
    "frequency": "Frequency",
    "abstinence": "Abstinence",
}
HABIT_TYPE_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in HABIT_TYPES
]

HABIT_DIFFICULTIES: list[tuple[str, str]] = [
    ("very_easy", "Very Easy (2-minute entry)"),
    ("easy", "Easy"),
    ("moderate", "Moderate"),
    ("challenging", "Challenging"),
    ("hard", "Hard — Stretch commitment"),
]
HABIT_DIFFICULTY_LABELS: dict[str, str] = {
    "very_easy": "Very Easy",
    "easy": "Easy",
    "moderate": "Moderate",
    "challenging": "Challenging",
    "hard": "Hard",
}
HABIT_DIFFICULTY_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in HABIT_DIFFICULTIES
]

HABIT_SCHEDULE_TYPES: tuple[str, ...] = (
    "daily",
    "specific_weekdays",
    "times_per_week",
    "interval_days",
)
HABIT_SCHEDULE_LABELS: dict[str, str] = {
    "daily": "Every day",
    "specific_weekdays": "Specific weekdays",
    "times_per_week": "Flexible weekly target",
    "interval_days": "Every N days",
}
HABIT_SCHEDULE_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in HABIT_SCHEDULE_LABELS.items()
]

WEEKDAY_BITS: list[tuple[int, str]] = [
    (1, "Mon"),
    (2, "Tue"),
    (4, "Wed"),
    (8, "Thu"),
    (16, "Fri"),
    (32, "Sat"),
    (64, "Sun"),
]
WEEKDAY_BIT_CHOICES: list[SelectChoice] = [
    SelectChoice(str(bit), label) for bit, label in WEEKDAY_BITS
]


def encode_weekdays_mask(bits: list[int] | list[str] | None) -> int:
    """Encode selected weekday bit values into an integer bitmask (1..127)."""
    if not bits:
        return 0
    mask = 0
    valid_bits = {bit for bit, _ in WEEKDAY_BITS}
    for raw in bits:
        val = int(raw)
        if val in valid_bits:
            mask |= val
    return mask


def decode_weekdays_mask(mask: int | None) -> list[int]:
    """Decode an integer weekday bitmask into ordered bit values."""
    if not mask:
        return []
    return [bit for bit, _ in WEEKDAY_BITS if mask & bit]


def format_schedule_summary(
    schedule_type: str,
    weekdays_mask: int | None = None,
    times_per_week: int | None = None,
    interval_days: int | None = None,
    preferred_time=None,
) -> str:
    """Return a human-readable schedule summary string."""
    if schedule_type == "daily":
        base = "Every day"
    elif schedule_type == "specific_weekdays":
        labels = [label for bit, label in WEEKDAY_BITS if weekdays_mask and (weekdays_mask & bit)]
        base = ", ".join(labels) if labels else "Specific weekdays"
    elif schedule_type == "times_per_week":
        count = times_per_week or 1
        base = f"{count}x per week"
    elif schedule_type == "interval_days":
        days = interval_days or 2
        base = "Every day" if days == 1 else f"Every {days} days"
    else:
        base = schedule_type

    if preferred_time is not None:
        return f"{base} at {preferred_time.strftime('%H:%M')}"
    return base


HABIT_LOG_STATUSES: tuple[str, ...] = (
    "in_progress",
    "completed",
    "minimum_version",
    "partially_completed",
    "skipped_intentionally",
    "missed",
)
HABIT_LOG_STATUS_LABELS: dict[str, str] = {
    "in_progress": "In Progress",
    "completed": "Completed",
    "minimum_version": "2-Min Win",
    "partially_completed": "Partially Completed",
    "skipped_intentionally": "Intentional Skip",
    "missed": "Missed",
}
HABIT_LOG_STATUS_CHOICES: list[SelectChoice] = [
    SelectChoice("completed", "Completed — Full target or abstinence honored"),
    SelectChoice("minimum_version", "2-Min Win — Minimum version completed"),
    SelectChoice("partially_completed", "Partially Completed — Made measurable progress"),
    SelectChoice("in_progress", "In Progress — Started / working on it today"),
    SelectChoice("skipped_intentionally", "Intentional Skip — Planned rest or valid exception"),
    SelectChoice("missed", "Missed — Did not happen (diagnostic)"),
]

EVALUATED_HABIT_STATE_LABELS: dict[str, str] = {
    "not_scheduled": "Not Scheduled",
    "not_yet_due": "Not Yet Due",
    "in_progress": "In Progress",
    "partially_completed": "Partially Completed",
    "minimum_version": "2-Min Win",
    "completed": "Completed",
    "skipped_intentionally": "Intentional Skip",
    "missed": "Missed",
}

EXPERIENCED_DIFFICULTY_LABELS: dict[int, str] = {
    1: "1 — Effortless",
    2: "2 — Light effort",
    3: "3 — Moderate",
    4: "4 — Challenging",
    5: "5 — Very demanding",
}
EXPERIENCED_DIFFICULTY_CHOICES: list[SelectChoice] = [
    SelectChoice("", "Not rated"),
] + [SelectChoice(str(k), v) for k, v in EXPERIENCED_DIFFICULTY_LABELS.items()]

TASK_PRIORITIES: tuple[str, ...] = ("low", "medium", "high")
TASK_PRIORITY_LABELS: dict[str, str] = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
}
TASK_PRIORITY_CHOICES: list[SelectChoice] = [
    SelectChoice("high", "High — Important today"),
    SelectChoice("medium", "Medium"),
    SelectChoice("low", "Low"),
]

TASK_STATUSES: tuple[str, ...] = ("pending", "in_progress", "completed", "cancelled")
TASK_STATUS_LABELS: dict[str, str] = {
    "pending": "To Do",
    "in_progress": "In Progress",
    "completed": "Completed",
    "cancelled": "Cancelled",
}

COMMITMENT_STATUSES: tuple[str, ...] = (
    "active",
    "fulfilled",
    "missed",
    "rescheduled",
    "cancelled",
    "excused",
)
COMMITMENT_STATUS_LABELS: dict[str, str] = {
    "active": "Active",
    "fulfilled": "Fulfilled",
    "missed": "Missed",
    "rescheduled": "Rescheduled",
    "cancelled": "Cancelled",
    "excused": "Legitimate Exception",
}

COMMITMENT_FREQUENCIES: tuple[str, ...] = ("one_time", "daily", "weekly", "custom")
COMMITMENT_FREQUENCY_LABELS: dict[str, str] = {
    "one_time": "One-time promise",
    "daily": "Daily commitment",
    "weekly": "Weekly commitment",
    "custom": "Custom cadence",
}
COMMITMENT_FREQUENCY_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in COMMITMENT_FREQUENCY_LABELS.items()
]

COMMITMENT_PERIODS: tuple[str, ...] = ("14d", "30d", "90d", "all")
COMMITMENT_PERIOD_LABELS: dict[str, str] = {
    "14d": "Last 14 days",
    "30d": "Last 30 days",
    "90d": "Last 90 days",
    "all": "All time",
}


def suggest_commitment_adjustment(
    *,
    obstacle_tag: str,
    was_unrealistic: bool,
    minimum_effort: str | None = None,
) -> str:
    """Return a calm, actionable commitment adjustment suggestion for the Recovery Protocol."""
    if was_unrealistic:
        if minimum_effort:
            return (
                f"Scope was too ambitious for your current week. Shrink the next commitment down to "
                f"your minimum acceptable effort ('{minimum_effort}') or extend the deadline."
            )
        return (
            "Scope was too ambitious for your current bandwidth. Cut the target in half or extend "
            "the deadline so keeping the promise feels realistic."
        )

    suggestions = {
        "low_energy": "Schedule this commitment earlier in the day or pair it with a smaller 10-minute minimum effort.",
        "forgot_cue": "Attach the promise to a fixed daily anchor (e.g., right after morning coffee) and set a visible reminder.",
        "environment_friction": "Prepare your workspace or tools the night before so starting takes under 2 minutes.",
        "over_scoped": "Break the promise into a smaller milestone you can finish in a single focused session.",
        "schedule_conflict": "Reserve an explicit calendar block before accepting new commitments on busy days.",
        "emotional_resistance": "Lower the startup threshold to a 2-minute entry step so momentum builds before resistance.",
    }
    return suggestions.get(
        obstacle_tag,
        "Review what created friction, trim the scope slightly, and choose one concrete next step to rebuild momentum.",
    )


SELF_EFFICACY_RECORD_TYPES: tuple[str, ...] = ("achievement", "difficult_task", "skill_growth")
SELF_EFFICACY_TYPE_LABELS: dict[str, str] = {
    "achievement": "Achievement",
    "difficult_task": "Difficult Task Completed",
    "skill_growth": "Recognized Skill Growth",
}
SELF_EFFICACY_TYPE_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in SELF_EFFICACY_TYPE_LABELS.items()
]

INTENTION_STATUSES: tuple[str, ...] = ("active", "paused", "archived")
INTENTION_STATUS_LABELS: dict[str, str] = {
    "active": "Active",
    "paused": "Paused",
    "archived": "Archived",
}

CHALLENGE_STATUSES: tuple[str, ...] = ("planned", "completed", "modified", "skipped_wisely")
CHALLENGE_STATUS_LABELS: dict[str, str] = {
    "planned": "Planned",
    "completed": "Completed",
    "modified": "Modified Scope",
    "skipped_wisely": "Skipped Wisely (Rest / Boundary)",
}
CHALLENGE_RESOLVE_CHOICES: list[SelectChoice] = [
    SelectChoice("completed", "Completed — Acted according to priorities despite resistance"),
    SelectChoice("modified", "Modified Scope — Adapted to stay realistic and healthy"),
    SelectChoice("skipped_wisely", "Skipped Wisely — Respected rest, health, or boundary"),
]

DISCOMFORT_CHALLENGE_EXAMPLES: list[dict[str, str]] = [
    {
        "title": "Start studying despite low motivation",
        "resistance": "Feeling tired or wanting to delay until mood improves",
        "boundary": "Stop if genuinely ill or sleep-deprived; commit only to a focused 15-minute start.",
    },
    {
        "title": "Complete an important task before entertainment",
        "resistance": "Urge to check feeds, videos, or messages right after opening laptop",
        "boundary": "Take a 5-minute break first if overwhelmed; avoid skipping meals or rest.",
    },
    {
        "title": "Exercise according to the planned schedule",
        "resistance": "Mental inertia before changing clothes or stepping outside",
        "boundary": "Scale down intensity if sore or unwell; never push through sharp pain.",
    },
]

PRIORITY_ALIGNMENT_LEVELS: tuple[str, ...] = ("yes", "mostly", "partially", "no")
PRIORITY_ALIGNMENT_LABELS: dict[str, str] = {
    "yes": "Yes — Clearly aligned",
    "mostly": "Mostly — Aligned with minor drift",
    "partially": "Partially — Mixed alignment",
    "no": "No — Off track today",
}
PRIORITY_ALIGNMENT_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in PRIORITY_ALIGNMENT_LABELS.items()
]

FOCUS_SESSION_TYPES: tuple[str, ...] = (
    "pomodoro",
    "custom",
    "short_break",
    "long_break",
)
FOCUS_WORK_TYPES: tuple[str, ...] = ("pomodoro", "custom")
FOCUS_SESSION_TYPE_LABELS: dict[str, str] = {
    "pomodoro": "Pomodoro (25m)",
    "custom": "Custom Focus",
    "short_break": "Short Break (5m)",
    "long_break": "Long Break (15m)",
}
FOCUS_SESSION_TYPE_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in FOCUS_SESSION_TYPE_LABELS.items()
]

OBSTACLE_TAGS: list[tuple[str, str]] = [
    ("low_energy", "Low energy or fatigue"),
    ("forgot_cue", "Forgot or missed cue"),
    ("environment_friction", "Environment friction"),
    ("over_scoped", "Target felt too big"),
    ("schedule_conflict", "Schedule conflict"),
    ("emotional_resistance", "Stress or resistance"),
    ("other", "Other"),
]
OBSTACLE_TAG_LABELS: dict[str, str] = dict(OBSTACLE_TAGS)
OBSTACLE_TAG_CHOICES: list[SelectChoice] = [
    SelectChoice("", "None / No obstacle"),
] + [SelectChoice(slug, label) for slug, label in OBSTACLE_TAGS]

HABIT_REVISION_TYPES: tuple[str, ...] = (
    "created",
    "target_change",
    "reschedule",
    "design_update",
    "status_change",
)
HABIT_REVISION_TYPE_LABELS: dict[str, str] = {
    "created": "Created",
    "target_change": "Target Adjusted",
    "reschedule": "Rescheduled",
    "design_update": "Design Updated",
    "status_change": "Status Changed",
}

EVIDENCE_SOURCE_TYPES: tuple[str, ...] = (
    "manual",
    "habit",
    "commitment",
    "focus_session",
    "recovery",
    "reflection",
)
EVIDENCE_SOURCE_LABELS: dict[str, str] = {
    "manual": "Logged Action",
    "habit": "Habit Practice",
    "commitment": "Kept Commitment",
    "focus_session": "Focus Session",
    "recovery": "Comeback",
    "reflection": "Daily Reflection",
}

GOAL_HORIZONS: tuple[str, ...] = ("short_term", "medium_term", "long_term")
GOAL_HORIZON_LABELS: dict[str, str] = {
    "short_term": "Short-Term (Weeks – 3 Months)",
    "medium_term": "Medium-Term (3 – 12 Months)",
    "long_term": "Long-Term (1+ Years)",
}
GOAL_HORIZON_SHORT_LABELS: dict[str, str] = {
    "short_term": "Short-Term",
    "medium_term": "Medium-Term",
    "long_term": "Long-Term",
}
GOAL_HORIZON_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in GOAL_HORIZON_LABELS.items()
]

GOAL_STATUSES: tuple[str, ...] = ("active", "paused", "completed", "abandoned")
GOAL_STATUS_LABELS: dict[str, str] = {
    "active": "Active",
    "paused": "Paused",
    "completed": "Completed",
    "abandoned": "Set Aside",
}
GOAL_STATUS_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in GOAL_STATUS_LABELS.items()
]

GOAL_PRIORITIES: tuple[str, ...] = ("low", "medium", "high")
GOAL_PRIORITY_LABELS: dict[str, str] = {
    "low": "Low",
    "medium": "Medium",
    "high": "High",
}
GOAL_PRIORITY_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in GOAL_PRIORITY_LABELS.items()
]

SKILL_LEVELS: tuple[str, ...] = (
    "not_assessed",
    "novice",
    "developing",
    "competent",
    "proficient",
    "advanced",
)
SKILL_ASSESSMENT_LEVELS: tuple[str, ...] = (
    "novice",
    "developing",
    "competent",
    "proficient",
    "advanced",
)
SKILL_LEVEL_LABELS: dict[str, str] = {
    "not_assessed": "Not Yet Assessed",
    "novice": "Novice — Guided exposure & fundamentals",
    "developing": "Developing — Practicing core patterns independently",
    "competent": "Competent — Reliable end-to-end execution",
    "proficient": "Proficient — Strong judgment across realistic problems",
    "advanced": "Advanced — Teaching & systems mastery",
}
SKILL_ASSESSMENT_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, SKILL_LEVEL_LABELS[slug]) for slug in SKILL_ASSESSMENT_LEVELS
]

AI_DATA_SCOPES: list[tuple[str, str]] = [
    ("habits", "Habit history & consistency"),
    ("commitments", "Personal commitments & recoveries"),
    ("tasks", "Daily task completion & reschedules"),
    ("focus", "Focus sessions & interruptions"),
    ("reflections", "Daily reflections (private journal notes)"),
    ("goals", "Goal & milestone progress"),
    ("obstacles", "Failure reasons & obstacles"),
]
AI_DATA_SCOPE_SLUGS: tuple[str, ...] = tuple(slug for slug, _ in AI_DATA_SCOPES)
AI_DATA_SCOPE_LABELS: dict[str, str] = dict(AI_DATA_SCOPES)
AI_DATA_SCOPE_CHOICES: list[SelectChoice] = [
    SelectChoice(slug, label) for slug, label in AI_DATA_SCOPES
]

COACH_SUGGESTED_QUESTIONS: list[str] = [
    "Why am I struggling with consistency?",
    "Which habits are improving?",
    "Am I scheduling too many activities?",
    "What should I prioritize next week?",
    "How can I improve my study routine?",
]
