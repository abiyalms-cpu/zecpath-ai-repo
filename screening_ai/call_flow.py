"""
Day 31 -- Call flow logic: retry, clarification and safety fallbacks.

Day 29 designed what the AI should do when an answer goes wrong (silence,
confusion, a cut-off, a vague answer, a bad line) and when it should give up
politely. This module is that design as code, in the smallest form that can
be tested: one function that looks at one answer and says what to do next,
and one function that decides whether (and when) to call the candidate back.

It does not place a call, listen, or speak. It takes the answer object that
edge_cases.safe_build_answer() (or Day 25's build_semantic_answer) already
produced and returns a decision a future call engine can act on:

    {"action": "accept" | "follow_up" | "recover" | "skip_not_captured" | "end_call",
     "step": which recovery or follow-up line,
     "say": what the AI says (English),
     "then": "ask_question" | "ask_fallback" | "listen" | "next_question" | None, ...}

All limits are the Day 29 starting defaults and are configurable; none has
been tested on a real call. PRD anchors: Phase 3 / Phase 29 (retry after 1
hour, maximum attempts configurable, call status Answered / Missed / Failed,
office-time call window), Phase 4 (polite tone), Phase 64 (clarify doubts
without leading the candidate).
"""

from datetime import datetime, timedelta

from screening_ai.edge_cases import (
    BAD_INPUT, LOW_CONFIDENCE, PROBLEM_REASONS, PROCESSING_ERROR, UNINTELLIGIBLE, UNSUPPORTED_LANGUAGE,
)
from utils.logger import get_logger

logger = get_logger(__name__)


# ---------- limits (Day 29, section 6) ----------

DEFAULT_LIMITS = {
    "attempts_mandatory": 3,        # the question as first asked + 2 recoveries
    "attempts_optional": 2,         # the question as first asked + 1 recovery
    "follow_ups_per_question": 1,
    "follow_ups_per_call": 3,
    "failed_in_a_row": 3,           # unanswered questions in a row before the call ends
    "max_prompts_per_call": 40,     # hard stop so a call can never loop forever
    "silence_seconds": 5,           # how long the call engine waits before speaking again
    "retry_delay_minutes": 60,      # PRD Phase 3
    "max_call_attempts": 3,         # PRD says "configurable"; 3 is our starting value
    "call_window": (10, 18),        # PRD Phase 3 example: 10 AM - 6 PM
}


# ---------- what the AI says (English only, from the Day 29 tables) ----------
# step -> (line, what the call engine does next)

SAY = {
    "gentle_check": ("Hello, are you still there? Take your time.", "listen"),
    "re_ask": ("Sorry, let me ask that again, a little slower.", "ask_question"),
    "ask_to_repeat": ("Sorry, I didn't catch that, could you say it again?", "listen"),
    "let_them_finish": ("Sorry, I think you got cut off, could you finish that?", "listen"),
    "redirect_and_re_ask": ("Thanks for sharing that. Let me come back to my question.", "ask_question"),
    "fallback_question": ("Sure, let me put that another way.", "ask_fallback"),
    "ask_for_english": ("Sorry, could you answer that in English? A short sentence is fine.", "listen"),
    "repeat_question": ("Of course.", "ask_question"),
    "explain_simply": ("Sure, let me put that another way.", "ask_fallback"),
    "note_for_recruiter": ("I'll note that down for the recruiter.", "ask_question"),
    "move_on": ("No problem, we can come back to that.", "next_question"),
    "confirm_location": ("Just to confirm, could you work from the job's city?", "listen"),
    "ask_missing_skill": ("The role also needs some skills you have not mentioned. Have you used any of them?", "listen"),
}

END_LINES = {
    "bad_time": "No problem at all, we'll call you back a bit later. Thanks for your time.",
    "line_trouble": "Sorry, the line doesn't seem great. We'll try you again shortly. Thank you for your patience.",
    "asked_to_stop": "Of course, thank you for your time. Take care.",
}

# Day 29, section 4: an easier version of each question, same answer type.
FALLBACK_QUESTIONS = {
    "introduction": "Just tell me your name and what kind of work you do right now.",
    "education": "What was the last degree or course you completed?",
    "experience": "Roughly how many years have you been working, even if it is not exact?",
    "skills": "Of the tools in this job, which ones have you used? Even one or two is fine.",
    "location": "Would it be possible for you to work from that city?",
    "salary": "Even a rough range is fine, there is no wrong answer.",
    "notice_period": "Roughly how many weeks would you need before you could join?",
}


# ---------- recovery ladders ----------
# For each kind of problem, the steps to try in order. The second item says
# whether the step uses up one of the question's attempts. A gentle check on
# silence does not: it is just the AI speaking again after the pause.

RECOVERY_LADDERS = {
    "no_answer": [("gentle_check", False), ("re_ask", True), ("fallback_question", True)],
    "poor_audio": [("ask_to_repeat", True), ("fallback_question", True)],
    "partial_answer": [("let_them_finish", True), ("fallback_question", True)],
    "off_topic": [("redirect_and_re_ask", True), ("fallback_question", True)],
    "vague": [("fallback_question", True)],
    "unsupported_language": [("ask_for_english", True)],
    "processing_error": [("ask_to_repeat", True)],
}

# edge_case code (from edge_cases.py) -> which ladder to use
_LADDER_FOR_EDGE_CASE = {
    UNINTELLIGIBLE: "poor_audio",
    LOW_CONFIDENCE: "poor_audio",
    UNSUPPORTED_LANGUAGE: "unsupported_language",
    BAD_INPUT: "processing_error",
    PROCESSING_ERROR: "processing_error",
}

# Why a question ended "not captured", in words a recruiter can read.
_NOT_CAPTURED_REASON = {
    "no_answer": "no answer given",
    "poor_audio": "the line was too noisy or unclear to understand",
    "partial_answer": "answer was cut off",
    "off_topic": "answer was off-topic",
    "vague": "answer was too vague to use",
    "unsupported_language": PROBLEM_REASONS[UNSUPPORTED_LANGUAGE],
    "processing_error": PROBLEM_REASONS[PROCESSING_ERROR],
    "clarification_request": "candidate kept asking about the question",
    "unknown": "answer could not be classified",
}


# ---------- reading what the candidate said about the call itself ----------

_STOP_PHRASES = [
    "stop calling", "don't call", "do not call", "dont call", "remove my number",
    "please stop", "end the call", "hang up",
]
_BAD_TIME_PHRASES = [
    "not a good time", "bad time", "call me later", "call me back", "call back later",
    "i'm busy", "i am busy", "in a meeting", "can't talk", "cannot talk", "not free right now",
]

_REPEAT_PHRASES = [
    "repeat", "say that again", "come again", "pardon", "didn't catch", "didn't get that", "could you say",
]
_EXPLAIN_PHRASES = [
    "what do you mean", "what does that mean", "do you mean", "didn't understand",
    "did not understand", "don't understand", "not sure what you mean",
]


def detect_end_request(raw_text):
    """"asked_to_stop", "bad_time" or None. Explicit phrases about the call
    only: "I'm not interested in relocating" is an answer, not a request to
    end the call."""
    spoken = (raw_text or "").lower() if isinstance(raw_text, str) else ""
    if any(p in spoken for p in _STOP_PHRASES):
        return "asked_to_stop"
    if any(p in spoken for p in _BAD_TIME_PHRASES):
        return "bad_time"
    return None


def clarification_kind(raw_text):
    """What kind of clarification the candidate wants:
    "repeat" (say it again), "explain" (say it more simply), or
    "other_question" (they asked something the AI cannot answer)."""
    spoken = (raw_text or "").lower() if isinstance(raw_text, str) else ""
    if any(p in spoken for p in _REPEAT_PHRASES):
        return "repeat"
    if any(p in spoken for p in _EXPLAIN_PHRASES):
        return "explain"
    return "other_question"


# ---------- call state ----------

def new_call_state(questions, limits=None):
    """A fresh state for one call. `questions` is the question bank's list of
    question dicts (id, category, mandatory, ...). Plain dicts throughout, so
    the state can be stored as JSON and resumed."""
    return {
        "limits": {**DEFAULT_LIMITS, **(limits or {})},
        "question_ids": [q["id"] for q in questions],
        "per_question": {},
        "captured": {},          # question_id -> "answered" | "declined"
        "not_captured": {},      # question_id -> {"problem": ..., "reason": ...}
        "failed_in_a_row": 0,
        "follow_ups": 0,
        "prompts": 0,
        "ended": None,           # None while the call is on, else the end reason
    }


def _question_state(state, question_id):
    return state["per_question"].setdefault(question_id, {
        "recoveries": 0, "ladder_position": {}, "clarifications": 0,
        "follow_ups": 0, "follow_up_asked": False,
    })


def _fallback_text(question):
    return FALLBACK_QUESTIONS.get(question.get("category"), question.get("text"))


def _action(action, step=None, then=None, question=None, **extra):
    decision = {"action": action, "step": step, "say": None, "then": then, "question_text": None}
    if step in SAY:
        decision["say"], default_then = SAY[step]
        decision["then"] = then or default_then
    if decision["then"] == "ask_fallback" and question is not None:
        decision["question_text"] = _fallback_text(question)
    decision.update(extra)
    return decision


def _end_call(state, reason):
    state["ended"] = reason
    logger.info("Call ending: %s", reason)
    return {
        "action": "end_call", "step": None, "say": END_LINES[reason], "then": None,
        "question_text": None, "end_reason": reason,
        "retry_later": reason != "asked_to_stop",
    }


def _give_up(state, question, problem):
    """Out of attempts for this question: record why, say move on."""
    reason = _NOT_CAPTURED_REASON.get(problem, _NOT_CAPTURED_REASON["unknown"])
    state["not_captured"][question["id"]] = {"problem": problem, "reason": reason}
    state["failed_in_a_row"] += 1
    logger.info("Question %s not captured (%s)", question["id"], reason)
    if state["failed_in_a_row"] >= state["limits"]["failed_in_a_row"]:
        return _end_call(state, "line_trouble")
    return _action("skip_not_captured", step="move_on", question=question, reason=reason)


def _recover(state, question, problem):
    """Next rung of the ladder for this problem, or give up if the question's
    attempts are used up or the ladder has run out."""
    qstate = _question_state(state, question["id"])
    limits = state["limits"]
    max_recoveries = (limits["attempts_mandatory"] if question.get("mandatory")
                      else limits["attempts_optional"]) - 1
    ladder = RECOVERY_LADDERS[problem]
    position = qstate["ladder_position"].get(problem, 0)

    while position < len(ladder):
        step, uses_attempt = ladder[position]
        if uses_attempt and qstate["recoveries"] >= max_recoveries:
            break
        position += 1
        qstate["ladder_position"][problem] = position
        if uses_attempt:
            qstate["recoveries"] += 1
        return _action("recover", step=step, question=question, problem=problem)

    return _give_up(state, question, problem)


def _follow_up(state, question, answer, context):
    """A follow-up for an answer that was usable but left something open.
    Returns a decision, or None if no follow-up is needed or allowed."""
    qstate = _question_state(state, question["id"])
    limits = state["limits"]
    if (qstate["follow_ups"] >= limits["follow_ups_per_question"]
            or state["follow_ups"] >= limits["follow_ups_per_call"]):
        return None

    step = None
    if (question.get("category") == "location" and question.get("expected_answer_type") == "yes_no"
            and answer.get("value") is None):
        step = "confirm_location"  # "I'm in Bangalore" said where, not yes or no
    elif question.get("category") == "skills" and context.get("required_skills_missing"):
        step = "ask_missing_skill"
    if step is None:
        return None

    qstate["follow_ups"] += 1
    qstate["follow_up_asked"] = True
    state["follow_ups"] += 1
    return _action("follow_up", step=step, question=question, problem=None)


def decide_next_action(state, question, answer, context=None):
    """The heart of the flow. Looks at one answer to one question and returns
    what the AI should do next. Never raises, and always terminates: a hard
    prompt cap ends the call if anything ever loops.

    `answer` is a semantic answer object (Day 25 shape; edge_case is read if
    present). `context` is optional: {"required_skills_missing": [...]}.
    """
    context = context or {}
    try:
        state["prompts"] += 1
        if state["prompts"] > state["limits"]["max_prompts_per_call"]:
            return _end_call(state, "line_trouble")

        end_request = detect_end_request(answer.get("raw_text"))
        if end_request:
            return _end_call(state, end_request)

        qstate = _question_state(state, question["id"])
        intent = answer.get("intent")
        edge_case = answer.get("edge_case")

        # 1. A usable answer (or a polite decline, which is a valid choice).
        if not edge_case and intent in ("answered", "declined"):
            state["captured"][question["id"]] = intent
            state["not_captured"].pop(question["id"], None)
            state["failed_in_a_row"] = 0
            if intent == "answered":
                follow_up = _follow_up(state, question, answer, context)
                if follow_up:
                    return follow_up
            return _action("accept", then="next_question")

        # 2. The reply to a follow-up was unclear: the first answer was
        #    already usable, so keep it and move on instead of pushing.
        if qstate["follow_up_asked"] and question["id"] in state["captured"]:
            return _action("accept", then="next_question", note="follow-up unclear, kept first answer")

        # 3. Confusion: the first time does not use up an attempt.
        if not edge_case and intent == "clarification_request":
            if qstate["clarifications"] == 0:
                qstate["clarifications"] = 1
                kind = clarification_kind(answer.get("raw_text"))
                step = {"repeat": "repeat_question", "explain": "explain_simply",
                        "other_question": "note_for_recruiter"}[kind]
                return _action("recover", step=step, question=question, problem="clarification_request")
            # asked again: now it counts, and the easier wording is used
            if qstate["recoveries"] < (state["limits"]["attempts_mandatory"] if question.get("mandatory")
                                       else state["limits"]["attempts_optional"]) - 1:
                qstate["recoveries"] += 1
                return _action("recover", step="explain_simply", question=question,
                               problem="clarification_request")
            return _give_up(state, question, "clarification_request")

        # 4. Everything else is a problem with a recovery ladder.
        if edge_case:
            problem = _LADDER_FOR_EDGE_CASE.get(edge_case, "processing_error")
        elif intent in RECOVERY_LADDERS:
            problem = intent
        else:
            logger.warning("Unknown answer intent %r for %s", intent, question["id"])
            return _give_up(state, question, "unknown")
        return _recover(state, question, problem)

    except Exception:  # safety fallback: never let the flow itself crash the call
        logger.exception("decide_next_action failed for %s", question.get("id"))
        state["failed_in_a_row"] += 1
        if state["failed_in_a_row"] >= state["limits"]["failed_in_a_row"]:
            return _end_call(state, "line_trouble")
        return _action("skip_not_captured", step="move_on", reason="the system hit an error on this question")


# ---------- call-level retry (PRD Phase 3 / Phase 29) ----------

# How each way a call can end is reported (Phase 29: Answered / Missed / Failed).
CALL_STATUS = {
    "completed": "Answered",
    "bad_time": "Answered",
    "asked_to_stop": "Answered",
    "not_answered": "Missed",
    "line_trouble": "Failed",
    "line_dropped": "Failed",
}


def _into_call_window(moment, window):
    """Moves a time that falls outside the office-time window to the next
    moment the window is open."""
    start_hour, end_hour = window
    if moment.hour < start_hour:
        return moment.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    if moment.hour >= end_hour:
        next_day = moment + timedelta(days=1)
        return next_day.replace(hour=start_hour, minute=0, second=0, microsecond=0)
    return moment


def plan_call_retry(ended_reason, attempts_so_far, now=None, limits=None):
    """Whether to call the candidate again, and when.

    `ended_reason` is how the call ended: "completed", "not_answered",
    "bad_time", "line_trouble", "line_dropped" or "asked_to_stop".
    `attempts_so_far` counts this call. `now` is a datetime (local office
    time); it defaults to the current time.
    """
    settings = {**DEFAULT_LIMITS, **(limits or {})}
    now = now or datetime.now()
    status = CALL_STATUS.get(ended_reason, "Failed")
    plan = {"call_status": status, "retry": False, "retry_at": None, "reason": None}

    if ended_reason == "completed":
        plan["reason"] = "call completed"
    elif ended_reason == "asked_to_stop":
        plan["reason"] = "candidate asked to stop, no automatic retry unless the recruiter asks"
    elif attempts_so_far >= settings["max_call_attempts"]:
        plan["reason"] = f"retry limit of {settings['max_call_attempts']} attempts reached"
    else:
        retry_at = _into_call_window(
            now + timedelta(minutes=settings["retry_delay_minutes"]), settings["call_window"]
        )
        plan.update(retry=True, retry_at=retry_at.isoformat(timespec="minutes"),
                    reason=f"retry in {settings['retry_delay_minutes']} minutes, inside the call window")
    return plan


def questions_for_retry(state, questions):
    """The questions the next call still has to ask: everything not already
    captured. An answered question is kept; a declined one is respected, not
    re-asked; one that ended 'not captured' is tried again."""
    return [q for q in questions if q["id"] not in state["captured"]]


# ---------- Honest gaps ----------
#
# - This is the decision logic only. There is no loop that actually places a
#   call, listens, speaks or waits 5 seconds -- that needs telephony and
#   speech-to-text, which this repo does not have yet.
# - Every limit and every line is a Day 29 starting default, English only,
#   and none has been tested with a real candidate.
# - "Asked to stop" and "bad time" are caught by a short phrase list. A
#   candidate who says "I'm not interested in this job" is not recognised as
#   withdrawing; that is read as an ordinary (probably off-topic) answer.
# - Repeated-answer detection from the Day 29 design is still not built.
# - The two follow-ups that need Day 26 / Day 27 checks during the call
#   (experience vs resume, years disagreeing) are still not built. Only the
#   city-statement and missing-required-skills follow-ups are.
# - The retry window is a plain 10-18 hour check on a local time. It knows
#   nothing about weekends, public holidays or the candidate's time zone.
# - A question that ends "not captured" because of a bad line is still
#   scored by Day 26 like silence (see the gaps in edge_cases.py).