"""
Day 33 -- the HR interview's state structure.

One interview is one plain dict that can be stored as JSON and picked up
again. It holds the three things the Day 33 brief names:

- Question ID          which question the interview is on (current_index into
                       question_ids), and every question is addressed by its id
- Response capture     what the candidate said, stored exactly as received
                       (raw_text) next to a cleaned version and a status
- Follow-up eligibility  whether the AI may ask one more thing about an answer,
                       and if not, why not (a plain-words reason)

It also tracks the conversation phase (introduction, core HR questions,
role-based evaluation, closing), which follows from the current question.

This is a data structure and the rules around it. It does not ask anything,
listen, or speak: a future interview engine would call these functions.

Answers are read with the same readable-answer layer the screening call uses
(screening_ai.edge_cases.safe_process_transcript), so a noisy line, silence or
an unreadable answer is recorded as such instead of crashing.
"""

from interview_ai.hr_categories import phase_of
from screening_ai.edge_cases import safe_process_transcript

# Starting values, not tuned on real interviews.
DEFAULT_LIMITS = {
    "follow_ups_per_question": 1,
    "follow_ups_per_interview": 4,
    # An answer of at least this many words is treated as already detailed, so
    # no follow-up is asked. A crude proxy: length is not the same as depth.
    "detailed_answer_words": 20,
}


def new_interview_state(questions, interview_id, candidate_id, job_id, limits=None):
    """A fresh state. `questions` is the "questions" list of a bank from
    hr_question_builder."""
    if not questions:
        raise ValueError("an interview needs at least one question")
    return {
        "interview_id": interview_id,
        "candidate_id": candidate_id,
        "job_id": job_id,
        "limits": {**DEFAULT_LIMITS, **(limits or {})},
        "question_ids": [q["id"] for q in questions],
        "current_index": 0,
        "phase": phase_of(questions[0]["category"]),
        "status": "in_progress",       # "completed" once the last question is done
        "responses": {},               # question_id -> response (see _new_response)
        "follow_ups_used": 0,
    }


def current_question(state, questions):
    """The question the interview is on, or None once it is completed."""
    if state["status"] == "completed":
        return None
    return questions[state["current_index"]]


def _word_count(text):
    return len(text.split()) if text else 0


def record_response(state, question, raw_text, confidence=None):
    """Stores what the candidate said to `question`. Returns the stored
    response. `raw_text` is kept exactly as received; None means silence."""
    record, check = safe_process_transcript(
        transcript_id=f"{state['interview_id']}_{question['id']}",
        candidate_id=state["candidate_id"],
        job_id=state["job_id"],
        question_id=question["id"],
        raw_text=raw_text,
        expected_answer_type=question["expected_answer_type"],
        confidence_level=confidence,
    )
    if record["edge_case"]:
        status = "unreadable"
    elif record["silence_detected"] or not record["normalized_text"]:
        status = "no_answer"
    else:
        status = "answered"

    response = {
        "question_id": question["id"],
        "raw_text": record["raw_text"],
        "normalized_text": record["normalized_text"],
        "value": record["parsed_value"],
        "status": status,               # "answered" | "no_answer" | "unreadable"
        "edge_case": record["edge_case"],
        "word_count": _word_count(record["normalized_text"]) if status == "answered" else 0,
        "follow_ups": [],               # [{"prompt": ..., "raw_text": ...}]
    }
    state["responses"][question["id"]] = response
    return response


def follow_up_eligibility(state, question):
    """Whether the AI may ask a follow-up about this question's answer.
    Returns {"eligible": bool, "reason": plain words}. The checks run in a fixed
    order, so the reason is always the first thing that rules it out."""
    limits = state["limits"]
    response = state["responses"].get(question["id"])

    if response is None:
        return {"eligible": False, "reason": "no answer has been recorded yet"}
    if not question["follow_up"]["allowed"]:
        return {"eligible": False, "reason": "this question does not take a follow-up"}
    if response["status"] != "answered":
        return {"eligible": False, "reason": "there is no readable answer to follow up on"}
    if len(response["follow_ups"]) >= limits["follow_ups_per_question"]:
        return {"eligible": False, "reason": "a follow-up was already asked for this question"}
    if state["follow_ups_used"] >= limits["follow_ups_per_interview"]:
        return {"eligible": False, "reason": "the follow-up limit for this interview is reached"}
    if response["word_count"] >= limits["detailed_answer_words"]:
        return {"eligible": False, "reason": "the answer was already detailed"}
    return {"eligible": True, "reason": "the answer was short"}


def start_follow_up(state, question):
    """If a follow-up is allowed, marks it as asked and returns its prompt.
    Returns None when it is not eligible."""
    if not follow_up_eligibility(state, question)["eligible"]:
        return None
    prompt = question["follow_up"]["prompt"]
    state["responses"][question["id"]]["follow_ups"].append({"prompt": prompt, "raw_text": None})
    state["follow_ups_used"] += 1
    return prompt


def record_follow_up_response(state, question, raw_text):
    """Stores the candidate's reply to the follow-up that was just asked. The
    first answer is never overwritten; the reply is added beside it."""
    response = state["responses"].get(question["id"])
    if response is None or not response["follow_ups"] or response["follow_ups"][-1]["raw_text"] is not None:
        raise ValueError("no follow-up is waiting for a reply on this question")
    response["follow_ups"][-1]["raw_text"] = raw_text
    return response


def advance(state, questions):
    """Moves to the next question and updates the phase. After the last
    question the phase is "closing" and the status is "completed"."""
    if state["status"] == "completed":
        return state
    state["current_index"] += 1
    if state["current_index"] >= len(questions):
        state["status"] = "completed"
        state["phase"] = "closing"
    else:
        state["phase"] = phase_of(questions[state["current_index"]]["category"])
    return state


def summarize(state):
    """Counts for a quick look at how the interview went."""
    counts = {"answered": 0, "no_answer": 0, "unreadable": 0}
    for response in state["responses"].values():
        counts[response["status"]] += 1
    counts["not_reached"] = len(state["question_ids"]) - len(state["responses"])
    counts["follow_ups_used"] = state["follow_ups_used"]
    return counts


# ---------- Honest gaps ----------
#
# - Eligibility is a rule on answer length, not on what was said. A long,
#   empty answer gets no follow-up and a short, complete one does. Dynamic,
#   adaptive follow-ups (PRD Phase 15) need to understand the answer; that is
#   not built, and the follow-up text is a fixed prompt per question.
# - An unreadable or silent answer is recorded but nothing here asks again or
#   recovers. The screening call has that logic (screening_ai/call_flow.py);
#   it is not wired into the HR interview.
# - There is no scoring of the answers (PRD Phase 16, 17, 20).
# - No video, audio or voice (PRD Phase 11-14), and the interview is English only.
# - The opening and closing lines live in hr_categories.py; nothing yet says
#   them. The state only records which phase the interview is in.