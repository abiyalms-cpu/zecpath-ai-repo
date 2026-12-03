"""
Day 33 -- the HR interview's categories and conversation phases.

Sources: the Day 33 brief and PRD Phase 15 ("AI HR Interview Question
Engine"). The brief lists six categories; PRD Phase 15 also lists
"role-specific HR questions", and the brief's "Role-based evaluation" phase
needs questions to ask, so a seventh category, role_fit, covers that. It is
the only category that is not in the brief's own list.

Kept as one place so a category or phase name is never typed differently in
two files (the same reason screening_ai/question_categories.py exists).
"""

# The four conversation phases, in the order the interview moves through them.
# "closing" has no questions: it is a short fixed goodbye.
PHASES = [
    {"key": "introduction", "label": "Introduction", "order": 1},
    {"key": "core_hr", "label": "Core HR questions", "order": 2},
    {"key": "role_based_evaluation", "label": "Role-based evaluation", "order": 3},
    {"key": "closing", "label": "Closing", "order": 4},
]

# The categories, in the order they are asked, and the phase each belongs to.
CATEGORIES = [
    {"key": "self_introduction", "label": "Self-introduction", "order": 1, "phase": "introduction"},
    {"key": "career_journey", "label": "Career journey", "order": 2, "phase": "core_hr"},
    {"key": "strengths_weaknesses", "label": "Strengths & weaknesses", "order": 3, "phase": "core_hr"},
    {"key": "teamwork_culture_fit", "label": "Teamwork & culture fit", "order": 4, "phase": "core_hr"},
    {"key": "career_goals", "label": "Career goals", "order": 5, "phase": "core_hr"},
    {"key": "availability_commitment", "label": "Availability & commitment", "order": 6, "phase": "core_hr"},
    {"key": "role_fit", "label": "Role-specific questions", "order": 7, "phase": "role_based_evaluation"},
]

PHASE_KEYS = [p["key"] for p in PHASES]
CATEGORY_KEYS = [c["key"] for c in CATEGORIES]

# What the AI says when the interview opens and closes. Plain wording on
# purpose; the voice, language and consent steps belong to other PRD phases
# (14, 13 and 25) and are not built here.
OPENING_SCRIPT = (
    "Hello, thank you for joining. This is a short conversation about you and "
    "your experience. There are no trick questions, so please answer in your own words."
)
CLOSING_SCRIPT = (
    "That was my last question. Thank you for your time today. "
    "The recruiting team will be in touch about the next steps."
)


def category_label(key):
    return next((c["label"] for c in CATEGORIES if c["key"] == key), None)


def phase_of(category_key):
    """The phase a category is asked in, or None for an unknown category."""
    return next((c["phase"] for c in CATEGORIES if c["key"] == category_key), None)