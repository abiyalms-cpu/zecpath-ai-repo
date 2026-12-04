"""
Day 34 -- the follow-up engine: adaptive questioning for the HR interview.

After the candidate answers a question, the engine decides whether to ask a
follow-up and which kind. It builds on the Day 33 interview state (the same
plain dict, still storable as JSON) and adds one section to it, state["adaptive"],
that remembers what has been asked so the interview does not repeat itself.

The decision is a short tree, run in this order (the reason for every "no" is
written in plain words, so a person can see why nothing was asked):

  Gates, any one of which stops the engine:
    1. an answer has been recorded
    2. the question takes follow-ups at all
    3. no earlier follow-up is still waiting for its reply
    4. fewer than 2 follow-ups on this question
    5. fewer than 6 follow-ups in the whole interview
    6. the latest answer is readable
    7. not easing off (the last 2 questions that take follow-ups were not both weak)

  Then the latest answer is read (hr_answer_analysis.py) and the trigger chosen:
    incomplete or vague  -> clarification, then an example
    no example           -> an example, then deepening
    simple               -> deepening        (simple responses -> deeper probe)
    confident            -> scenario         (confident responses -> scenario-based)

  Then the no-repeat rules remove a trigger when:
    - it was already used on this question
    - it is "example" and the candidate already gave one
    - its prompt has already been asked in this interview
    - the same trigger was just used on the last 2 follow-ups in a row

The first trigger left in the list is asked. If none is left, nothing is asked
and the reason says why. After a follow-up is answered, the REPLY is read the
same way, so an answer that starts vague and becomes clear can move on to a
scenario instead of a second clarification.

This module does not ask, listen or speak. A future interview engine would call
ask_follow_up() after each answer and record_follow_up_reply() after each reply.
"""

from interview_ai.hr_answer_analysis import WEAK_QUALITIES, analyze_answer
from interview_ai.hr_follow_up_prompts import TRIGGERS, prompt_for
from screening_ai.edge_cases import safe_process_transcript

# Starting values, not tuned on real interviews.
ADAPTIVE_LIMITS = {
    "follow_ups_per_question": 2,
    "follow_ups_per_interview": 6,
    # After this many weak first answers in a row, stop pressing and let the
    # interview move on, the way a person would.
    "ease_off_after_weak_answers": 2,
    # The same kind of follow-up is not used more than this many times in a row.
    "same_trigger_in_a_row": 2,
}

# Which triggers fit each reading of the answer, in the order they are tried.
TRIGGER_ORDER = {
    "incomplete": ["clarification", "example"],
    "vague": ["clarification", "example"],
    "no_example": ["example", "deepening"],
    "simple": ["deepening"],
    "confident": ["scenario"],
}


def start_adaptive_tracking(state, limits=None):
    """Adds the adaptive section to a Day 33 interview state. Safe to call
    once per interview; calling it again keeps what is already tracked."""
    if "adaptive" not in state:
        state["adaptive"] = {
            "limits": {**ADAPTIVE_LIMITS, **(limits or {})},
            "used_prompts": [],     # every follow-up prompt asked so far
            "questions": {},        # question_id -> {"first_quality", "triggers_used"}
            "decisions": [],        # every decision, asked or not, with its reason
        }
    return state


def _require_adaptive(state):
    if "adaptive" not in state:
        raise ValueError("call start_adaptive_tracking(state) first")
    return state["adaptive"]


def _is_waiting(entry):
    """A follow-up that has been asked and has no reply yet (not even silence)."""
    return entry.get("status") is None and entry.get("raw_text") is None


def _latest_reading(response):
    """The text the next decision should be based on: the latest follow-up
    reply if there is one, otherwise the first answer. Returns
    (text, raw_text, status)."""
    replies = [f for f in response["follow_ups"] if not _is_waiting(f)]
    if replies:
        last = replies[-1]
        raw = last.get("raw_text")
        text = last.get("normalized_text") or raw
        status = last.get("status") or ("answered" if isinstance(raw, str) and raw.strip() else "no_answer")
        return (text if isinstance(text, str) else ""), (raw if isinstance(raw, str) else None), status
    return response["normalized_text"], response["raw_text"], response["status"]


def _weak_streak(state, question):
    """How many of the questions just before this one (counting only those
    that take follow-ups) had a weak first answer, without a break."""
    adaptive = state["adaptive"]
    ids = state["question_ids"]
    streak = 0
    for qid in reversed(ids[:ids.index(question["id"])]):
        first_quality = adaptive["questions"].get(qid, {}).get("first_quality")
        if first_quality is None:
            continue                      # this question took no follow-up: skip it
        if first_quality in WEAK_QUALITIES:
            streak += 1
        else:
            break
    return streak


def _trailing_run(asked_triggers, trigger):
    run = 0
    for earlier in reversed(asked_triggers):
        if earlier != trigger:
            break
        run += 1
    return run


def _no(question, reason, quality=None):
    return {"ask": False, "question_id": question["id"], "quality": quality,
            "trigger": None, "difficulty": None, "prompt": None, "reason": reason}


def decide_follow_up(state, question):
    """Decides whether to ask a follow-up and which. Changes nothing in the
    state. Returns {"ask", "question_id", "quality", "trigger", "difficulty",
    "prompt", "reason"}."""
    adaptive = _require_adaptive(state)
    limits = adaptive["limits"]
    response = state["responses"].get(question["id"])

    # --- gates ---
    if response is None:
        return _no(question, "no answer has been recorded yet")
    if not question["follow_up"]["allowed"]:
        return _no(question, "this question does not take a follow-up")
    if response["follow_ups"] and _is_waiting(response["follow_ups"][-1]):
        return _no(question, "a follow-up is still waiting for its reply")
    if len(response["follow_ups"]) >= limits["follow_ups_per_question"]:
        return _no(question, "the follow-up limit for this question is reached")
    if state["follow_ups_used"] >= limits["follow_ups_per_interview"]:
        return _no(question, "the follow-up limit for this interview is reached")

    text, raw_text, status = _latest_reading(response)
    latest = analyze_answer(text, raw_text, status)
    quality = latest["quality"]
    if quality == "none":
        return _no(question, "there is no readable answer to follow up on", quality)

    depth = len(response["follow_ups"])
    if depth == 0 and _weak_streak(state, question) >= limits["ease_off_after_weak_answers"]:
        return _no(question, "easing off: the last "
                   f"{limits['ease_off_after_weak_answers']} answers were also weak", quality)

    # --- choose the trigger ---
    first = analyze_answer(response["normalized_text"], response["raw_text"], response["status"])
    already_has_example = first["has_example"] or latest["has_example"]
    tracking = adaptive["questions"].get(question["id"], {})
    used_here = tracking.get("triggers_used", [])
    asked_triggers = [d["trigger"] for d in adaptive["decisions"] if d["ask"]]

    skipped = []
    for trigger in TRIGGER_ORDER[quality]:
        prompt = prompt_for(question["slot"], trigger)
        if prompt is None:
            skipped.append(f"{trigger}: no prompt is written for this question")
        elif trigger in used_here:
            skipped.append(f"{trigger}: already asked on this question")
        elif trigger == "example" and already_has_example:
            skipped.append("example: the candidate already gave one")
        elif prompt in adaptive["used_prompts"]:
            skipped.append(f"{trigger}: that prompt was already asked")
        elif _trailing_run(asked_triggers, trigger) >= limits["same_trigger_in_a_row"]:
            skipped.append(f"{trigger}: used on the last {limits['same_trigger_in_a_row']} follow-ups in a row")
        else:
            label = TRIGGERS[trigger]["label"].lower()
            return {
                "ask": True, "question_id": question["id"], "quality": quality,
                "trigger": trigger, "difficulty": TRIGGERS[trigger]["difficulty"],
                "prompt": prompt,
                "reason": f"{'; '.join(latest['reasons'])}, so ask a {label} follow-up",
            }
    return _no(question, "no suitable follow-up is left for this answer (" + "; ".join(skipped) + ")", quality)


def ask_follow_up(state, question):
    """Decides, writes the decision into the state's log, and if a follow-up
    is to be asked, records it (waiting for its reply). Returns the decision;
    decision["prompt"] is what the AI should say."""
    adaptive = _require_adaptive(state)
    response = state["responses"].get(question["id"])
    tracking = adaptive["questions"].setdefault(
        question["id"], {"first_quality": None, "triggers_used": []})

    # Remember how the first answer read, once, so later questions can tell
    # whether the candidate has been giving weak answers in a row.
    if response is not None and tracking["first_quality"] is None and question["follow_up"]["allowed"]:
        tracking["first_quality"] = analyze_answer(
            response["normalized_text"], response["raw_text"], response["status"])["quality"]

    decision = decide_follow_up(state, question)
    adaptive["decisions"].append(dict(decision))

    if decision["ask"]:
        response["follow_ups"].append({
            "prompt": decision["prompt"], "raw_text": None,
            "trigger": decision["trigger"], "difficulty": decision["difficulty"],
        })
        state["follow_ups_used"] += 1
        tracking["triggers_used"].append(decision["trigger"])
        adaptive["used_prompts"].append(decision["prompt"])
    return decision


def record_follow_up_reply(state, question, raw_text, confidence=None):
    """Stores the candidate's reply to the follow-up just asked, read with the
    same readable-answer check as every other answer. The first answer is never
    overwritten; the reply is added to the follow-up entry. None means silence."""
    response = state["responses"].get(question["id"])
    if response is None or not response["follow_ups"] or not _is_waiting(response["follow_ups"][-1]):
        raise ValueError("no follow-up is waiting for a reply on this question")
    entry = response["follow_ups"][-1]

    record, _ = safe_process_transcript(
        transcript_id=f"{state['interview_id']}_{question['id']}_follow_up_{len(response['follow_ups'])}",
        candidate_id=state["candidate_id"],
        job_id=state["job_id"],
        question_id=question["id"],
        raw_text=raw_text,
        expected_answer_type="free_text",
        confidence_level=confidence,
    )
    if record["edge_case"]:
        status = "unreadable"
    elif record["silence_detected"] or not record["normalized_text"]:
        status = "no_answer"
    else:
        status = "answered"

    entry.update({
        "raw_text": record["raw_text"],
        "normalized_text": record["normalized_text"],
        "status": status,
        "edge_case": record["edge_case"],
        "word_count": len(record["normalized_text"].split()) if status == "answered" else 0,
    })
    return entry


def summarize_follow_ups(state):
    """Counts for a quick look: how many follow-ups of each kind were asked,
    and how many decisions ended in "nothing to ask"."""
    adaptive = _require_adaptive(state)
    by_trigger = {trigger: 0 for trigger in TRIGGERS}
    for tracking in adaptive["questions"].values():
        for trigger in tracking["triggers_used"]:
            by_trigger[trigger] += 1
    return {
        "asked": sum(by_trigger.values()),
        "by_trigger": by_trigger,
        "not_asked": sum(1 for d in adaptive["decisions"] if not d["ask"]),
    }


# ---------- Honest gaps ----------
#
# - The engine reads wording, not meaning (see hr_answer_analysis.py). It can ask
#   a scenario of a long answer that said nothing, and an example of a short answer
#   that was complete. Every choice is explainable, which is the point, but none
#   of it has been checked against real interviews.
# - The prompts are fixed sentences chosen per slot and trigger. They do not
#   use the candidate's own words, so this is adaptive in WHICH follow-up it
#   picks, not in writing one. PRD Phase 15 and 39 want that second step.
# - The limits (2 per question, 6 per interview, ease off after 2 weak answers,
#   the same trigger at most twice in a row) are starting values, not tuned.
# - "Easing off" skips follow-ups after two weak answers in a row, so a candidate
#   who keeps answering vaguely is probed less, not more. That is a deliberate
#   choice (do not press), and the weak answers are still stored for the recruiter.
# - A bad line or silence is recorded but not re-asked; the screening call's
#   retry logic (screening_ai/call_flow.py) is not wired in here.
# - No scoring (PRD Phase 16, 17, 20), no voice, no video (Phase 11-14), English only.
# - This sits beside the Day 33 follow-up rule (a fixed prompt, asked when the
#   answer is under 20 words). It does not replace it in code: a caller chooses
#   one. Both write into the same state.