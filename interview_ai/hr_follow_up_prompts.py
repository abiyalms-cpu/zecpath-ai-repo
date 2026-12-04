"""
Day 34 -- the follow-up triggers and the prompts behind them.

A follow-up has a TRIGGER, which is the reason it is asked, and a PROMPT, which
is the sentence the AI says. The four triggers:

    clarification   the answer was too short or vague: ask them to say it more clearly
    example         the answer had no concrete example: ask for a real one
    deepening       the answer was clear but light: probe deeper (why, result, learning)
    scenario        the answer was confident and concrete: ask a "what if"

The first three are the brief's triggers (clarification, deepening questions,
example-based prompts). The fourth carries the brief's "confident responses ->
scenario-based follow-up".

Prompts are written per SLOT (the Day 33 question slots), so every follow-up
fits the question it follows, and two questions in the same category never
share a sentence. Only slots that take a follow-up have prompts. The two that do
not (the introduction and the two availability questions) have none, as in Day 33.

The prompts are fixed sentences. The engine chooses WHICH one to ask from how
the answer reads; it does not write a new sentence from the candidate's words.
That is a stated gap (see the bottom).

Like the questions, the prompts stay on work, study and availability.
"""

TRIGGERS = {
    "clarification": {
        "label": "Clarification",
        "when": "the answer was too short or vague",
        "difficulty": "easier",
    },
    "example": {
        "label": "Example-based",
        "when": "the answer had no concrete example",
        "difficulty": "same level",
    },
    "deepening": {
        "label": "Deepening",
        "when": "the answer was clear but light on detail",
        "difficulty": "deeper",
    },
    "scenario": {
        "label": "Scenario-based",
        "when": "the answer was confident and concrete",
        "difficulty": "harder",
    },
}

TRIGGER_KEYS = list(TRIGGERS)

FOLLOW_UP_PROMPTS = {
    "career_journey_01": {
        "clarification": "I want to be sure I follow. Could you walk me through that again, step by step?",
        "example": "Could you pick one project or role from that and tell me what you actually did in it?",
        "deepening": "What was the most important thing you learned along the way?",
        "scenario": "Suppose you joined a team that works very differently from what you are used to. How would you settle in?",
    },
    "strengths_weaknesses_01": {
        "clarification": "Sorry, I did not quite catch that. Could you name your strongest point in a sentence or two?",
        "example": "Could you give me a specific example of that strength in action?",
        "deepening": "How has that strength helped you in your work or studies?",
        "scenario": "Imagine a deadline is close and a teammate is stuck. How would that strength come into play?",
    },
    "strengths_weaknesses_02": {
        "clarification": "Sorry, I did not quite catch that. Could you say which area you are working on, in a sentence or two?",
        "example": "Could you tell me about a time when that area made things harder for you?",
        "deepening": "What have you tried so far to improve it?",
        "scenario": "Suppose that area comes up on an important task with a tight deadline. How would you handle it?",
    },
    "teamwork_culture_fit_01": {
        "clarification": "Could you tell me a little more about that? I would like to understand your part in it.",
        "example": "Could you describe one specific moment from that, and what you did in it?",
        "deepening": "What was the outcome, and what would you do differently now?",
        "scenario": "Suppose a teammate disagrees with your approach halfway through. What would you do?",
    },
    "teamwork_culture_fit_02": {
        "clarification": "Could you say a little more about the kind of team you mean?",
        "example": "Could you give me an example of when that kind of environment worked well for you?",
        "deepening": "What makes that kind of environment work better for you than others?",
        "scenario": "Suppose your team's way of working turned out to be different from that. How would you adapt?",
    },
    "career_goals_01": {
        "clarification": "Could you put that in one or two clear sentences? What is the main thing you are aiming for?",
        "example": "Could you tell me about something you have already done that moves you towards that?",
        "deepening": "What steps are you taking towards that?",
        "scenario": "If reaching that took longer than you expected, what would you do in the meantime?",
    },
    "role_fit_01": {
        "clarification": "Could you say a little more about what draws you to it, so I am sure I understood?",
        "example": "Could you give me an example from your own work or studies that connects to this role?",
        "deepening": "What would you hope to contribute in that role?",
        "scenario": "Imagine your first week is busy and priorities keep changing. How would you decide what to do first?",
    },
    "role_fit_02": {
        "clarification": "Could you explain that a little more clearly? I want to be sure I follow.",
        "example": "Could you give me an example of how you have handled something like that before?",
        "deepening": "What has worked best for you so far, and why?",
        "scenario": "Suppose a new tool or method became important and you had little time to learn it. What would you do?",
    },
}


def prompt_for(slot, trigger):
    """The prompt for this slot and trigger, or None if the slot has no
    follow-ups or the trigger is unknown."""
    return FOLLOW_UP_PROMPTS.get(slot, {}).get(trigger)


# ---------- Honest gaps ----------
#
# - The prompts are fixed sentences. The engine picks one from how the answer
#   reads; it does not echo or build on the candidate's own words. PRD Phase 15
#   and 39 describe follow-ups generated from the answer, which needs real
#   language understanding and is not built.
# - One prompt per slot and trigger, so a slot can only be probed four ways.
# - The wording has been read by the developer only. No recruiter or candidate
#   has heard these sentences, and a "what if" may sound stiff or abrupt.
# - The scenarios are general. They are not tailored to the role (PRD Phase 17
#   covers situational judgement as its own assessment, later).
# - English only.