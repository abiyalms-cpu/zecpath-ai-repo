"""
Day 33 -- the HR interview's question templates.

The question bank is built from SLOTS, not from one fixed list. A slot is one
thing the interview wants to find out ("how do they work with others?"). Each
slot has one or more VARIANTS: the same question worded for a particular kind
of candidate or role. The builder (hr_question_builder.py) picks one variant
per slot, so every interview has the same 11 slots in the same order, and only
the wording changes.

A variant can be tied to:
- level      "fresher" or "experienced"   (about the candidate)
- role_type  "technical" or "non_technical" (about the job)

A variant with no conditions is the default and must exist for every slot.
When several variants match, the most specific one wins (a variant that names
both level and role_type beats one that names only one).

Placeholders: {role_title} is filled from the job description.

Questions are written to stay on work, study and availability. They do not
ask about age, marital status, children, religion or health, in line with the
PRD's bias-reduced screening goal (Phase 2).

Follow-ups here are FIXED prompts chosen per slot. The PRD (Phase 15) asks for
dynamic, adaptive follow-ups generated from what the candidate said; that is
not built. See the honest-gaps block at the bottom.
"""

LEVELS = ["fresher", "experienced"]
ROLE_TYPES = ["technical", "non_technical"]


def _variant(text, level=None, role_type=None):
    return {"text": text, "level": level, "role_type": role_type}


def _follow_up(prompt):
    return {"allowed": True, "prompt": prompt}


_NO_FOLLOW_UP = {"allowed": False, "prompt": None}


SLOTS = [
    {
        "slot": "self_introduction_01",
        "category": "self_introduction",
        "expected_answer_type": "free_text",
        "follow_up": _NO_FOLLOW_UP,
        "variants": [
            _variant("Could you start by telling me a little about yourself and your background?"),
            _variant("Could you start by telling me a little about yourself, your education and what you have been working on recently?",
                     level="fresher"),
            _variant("Could you start by telling me a little about yourself and what you do in your current or most recent role?",
                     level="experienced"),
        ],
    },
    {
        "slot": "career_journey_01",
        "category": "career_journey",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("What was the most important thing you learned along the way?"),
        "variants": [
            _variant("Tell me about your journey so far, and the steps that brought you to this role."),
            _variant("Tell me about your studies so far, and any projects, internships or training you are proud of.",
                     level="fresher"),
            _variant("Walk me through your career so far, and what led you to move from one role to the next.",
                     level="experienced"),
        ],
    },
    {
        "slot": "strengths_weaknesses_01",
        "category": "strengths_weaknesses",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("Could you give me a specific example of that?"),
        "variants": [
            _variant("What would you say are your two or three strongest points?"),
        ],
    },
    {
        "slot": "strengths_weaknesses_02",
        "category": "strengths_weaknesses",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("What have you tried so far to improve it?"),
        "variants": [
            _variant("What is one area you are working to improve, and what are you doing about it?"),
        ],
    },
    {
        "slot": "teamwork_culture_fit_01",
        "category": "teamwork_culture_fit",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("What was the outcome, and what would you do differently now?"),
        "variants": [
            _variant("Tell me about a time you worked with other people to get something done, and what part you played."),
            _variant("Tell me about a time you worked with others on a project, and what part you played.",
                     role_type="technical"),
            _variant("Tell me about a time you worked with a team, a customer or a client to reach a goal, and what part you played.",
                     role_type="non_technical"),
        ],
    },
    {
        "slot": "teamwork_culture_fit_02",
        "category": "teamwork_culture_fit",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("Could you give me an example of when that worked well for you?"),
        "variants": [
            _variant("What kind of team and work environment helps you do your best work?"),
        ],
    },
    {
        "slot": "career_goals_01",
        "category": "career_goals",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("What steps are you taking towards that?"),
        "variants": [
            _variant("Where would you like your career to be in a few years?"),
            _variant("What would you like to learn in your first couple of years of work, and where would you like that to lead?",
                     level="fresher"),
            _variant("Where would you like to be in three to five years, and how would this role help you get there?",
                     level="experienced"),
        ],
    },
    {
        "slot": "availability_commitment_01",
        "category": "availability_commitment",
        "expected_answer_type": "duration",
        "follow_up": _NO_FOLLOW_UP,
        "variants": [
            _variant("How soon could you join if you were selected?"),
        ],
    },
    {
        "slot": "availability_commitment_02",
        "category": "availability_commitment",
        "expected_answer_type": "free_text",
        "follow_up": _NO_FOLLOW_UP,
        "variants": [
            _variant("Is there anything, such as relocation, working hours or further studies, "
                     "that we should know about when thinking about your availability and how long you plan to stay?"),
        ],
    },
    {
        "slot": "role_fit_01",
        "category": "role_fit",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("What would you hope to contribute in that role?"),
        "variants": [
            _variant("What interests you about the {role_title} role?"),
        ],
    },
    {
        "slot": "role_fit_02",
        "category": "role_fit",
        "expected_answer_type": "free_text",
        "follow_up": _follow_up("Could you give me an example?"),
        "variants": [
            _variant("What do you think would be the hardest part of working as a {role_title}, and how would you handle it?"),
            _variant("How do you keep your skills up to date in your field?", role_type="technical"),
        ],
    },
]


# ---------- Honest gaps ----------
#
# - The wording has been read by the developer only. No recruiter or candidate
#   has tried these questions, so a question may sound stiff or unclear.
# - Follow-up prompts are fixed per slot. They do not react to what the
#   candidate actually said (PRD Phase 15 asks for dynamic follow-ups).
# - Two level groups and two role types are the whole range. A mid-career
#   switcher, a returning professional or a mixed technical / business role
#   is placed in one of the two groups by a simple rule (see the builder).
# - English only (PRD Phase 4 wants Hindi, Malayalam, Tamil as well).
# - Technical depth is deliberately not asked here: the "technical" variants
#   are still HR-style questions. Technical questions belong to PRD Phase 37-40.