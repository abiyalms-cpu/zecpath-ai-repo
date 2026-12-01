from datetime import datetime

import pytest

from screening_ai.call_flow import (
    DEFAULT_LIMITS, FALLBACK_QUESTIONS, clarification_kind, decide_next_action, detect_end_request,
    new_call_state, plan_call_retry, questions_for_retry,
)
from screening_ai.edge_cases import safe_build_answer
from screening_ai.screening_report import load_question_bank

QUESTIONS = load_question_bank("financial_analyst")["questions"]
SKILLS = ["Excel", "Power BI", "SAP FICO"]


def _q(category, expected_type=None):
    return next(
        q for q in QUESTIONS
        if q["category"] == category and (expected_type is None or q["expected_answer_type"] == expected_type)
    )


def _say(state, question, raw_text, confidence_level=None):
    """What a call engine would do: turn what was said into an answer, then ask
    the flow what to do next."""
    answer, _ = safe_build_answer(
        transcript_id="t", candidate_id="c", job_id="j", question_id=question["id"],
        raw_text=raw_text, expected_answer_type=question["expected_answer_type"],
        category=question["category"], confidence_level=confidence_level,
        canonical_skills=SKILLS if question["expected_answer_type"] == "list" else None,
    )
    return decide_next_action(state, question, answer)


def _state():
    return new_call_state(QUESTIONS)


# ---------- the good path ----------

def test_a_usable_answer_is_accepted_and_kept():
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, "about seven years")
    assert decision["action"] == "accept"
    assert decision["then"] == "next_question"
    assert state["captured"][q["id"]] == "answered"


def test_a_declined_answer_is_accepted_without_pushing():
    state, q = _state(), _q("salary")
    decision = _say(state, q, "I would prefer not to say right now")
    assert decision["action"] == "accept"
    assert state["captured"][q["id"]] == "declined"
    assert state["failed_in_a_row"] == 0


# ---------- silence ----------

def test_silence_goes_gentle_check_then_re_ask_then_fallback_then_gives_up():
    state, q = _state(), _q("experience", "number")
    assert q["mandatory"]
    steps = [_say(state, q, None) for _ in range(4)]
    assert [s["step"] for s in steps] == ["gentle_check", "re_ask", "fallback_question", "move_on"]
    assert [s["action"] for s in steps] == ["recover", "recover", "recover", "skip_not_captured"]
    assert steps[2]["question_text"] == FALLBACK_QUESTIONS["experience"]
    assert state["not_captured"][q["id"]]["reason"] == "no answer given"


def test_an_optional_question_gets_fewer_attempts():
    # a mandatory question gets the fallback as a third attempt (see the
    # silence test above); an optional one stops after the re-ask
    state = _state()
    optional = next(x for x in QUESTIONS if x["category"] == "education" and not x["mandatory"])
    steps = [_say(state, optional, None) for _ in range(3)]
    assert [s["step"] for s in steps] == ["gentle_check", "re_ask", "move_on"]
    assert [s["action"] for s in steps] == ["recover", "recover", "skip_not_captured"]


def test_the_gentle_check_does_not_use_up_an_attempt():
    state, q = _state(), _q("experience", "number")
    _say(state, q, None)
    assert state["per_question"][q["id"]]["recoveries"] == 0


# ---------- poor audio / noise ----------

def test_a_noisy_line_asks_the_candidate_to_repeat_not_to_answer_again():
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, "[inaudible]")
    assert decision["action"] == "recover"
    assert decision["step"] == "ask_to_repeat"
    assert "didn't catch" in decision["say"]


def test_low_confidence_is_treated_like_a_bad_line():
    state, q = _state(), _q("experience", "number")
    assert _say(state, q, "seven years", confidence_level=0.2)["step"] == "ask_to_repeat"


def test_a_bad_line_that_clears_up_is_accepted():
    state, q = _state(), _q("experience", "number")
    assert _say(state, q, "[noise]")["action"] == "recover"
    decision = _say(state, q, "about seven years")
    assert decision["action"] == "accept"
    assert q["id"] in state["captured"]
    assert state["failed_in_a_row"] == 0


def test_a_noisy_line_that_never_clears_ends_as_not_captured_with_the_line_as_the_reason():
    state, q = _state(), _q("experience", "number")
    decisions = [_say(state, q, "[inaudible]") for _ in range(3)]
    assert decisions[-1]["action"] == "skip_not_captured"
    assert "noisy" in state["not_captured"][q["id"]]["reason"]


# ---------- language ----------

def test_an_answer_in_hindi_script_is_asked_to_be_repeated_in_english_once():
    state, q = _state(), _q("experience", "number")
    first = _say(state, q, "मुझे पांच साल का अनुभव है")
    assert first["step"] == "ask_for_english"
    second = _say(state, q, "मुझे पांच साल का अनुभव है")
    assert second["action"] == "skip_not_captured"
    assert "language" in state["not_captured"][q["id"]]["reason"]


def test_hinglish_is_just_accepted():
    state, q = _state(), _q("experience", "number")
    assert _say(state, q, "mujhe paanch saal ka experience hai")["action"] == "accept"


# ---------- confusion ----------

@pytest.mark.parametrize("text,kind,step", [
    ("can you repeat the question?", "repeat", "repeat_question"),
    ("pardon me", "repeat", "repeat_question"),
    ("what do you mean by total experience?", "explain", "explain_simply"),
    ("do you also hire freshers?", "other_question", "note_for_recruiter"),
])
def test_confusion_gets_the_right_response(text, kind, step):
    assert clarification_kind(text) == kind
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, text)
    assert decision["step"] == step
    assert decision["action"] == "recover"


def test_the_first_confusion_does_not_use_up_an_attempt():
    state, q = _state(), _q("experience", "number")
    _say(state, q, "what do you mean?")
    assert state["per_question"][q["id"]]["recoveries"] == 0


def test_explaining_uses_the_easier_wording_for_that_category():
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, "what do you mean by total experience?")
    assert decision["then"] == "ask_fallback"
    assert decision["question_text"] == FALLBACK_QUESTIONS["experience"]


def test_a_second_confusion_on_the_same_question_counts_as_an_attempt():
    state, q = _state(), _q("experience", "number")
    _say(state, q, "what do you mean?")
    second = _say(state, q, "sorry, what do you mean?")
    assert second["step"] == "explain_simply"
    assert state["per_question"][q["id"]]["recoveries"] == 1


def test_endless_confusion_eventually_moves_on():
    state, q = _state(), _q("experience", "number")
    actions = [_say(state, q, "what do you mean?")["action"] for _ in range(6)]
    assert "skip_not_captured" in actions
    assert state["not_captured"][q["id"]]["reason"] == "candidate kept asking about the question"


# ---------- cut off, vague, off-topic ----------

def test_a_vague_answer_gets_the_easier_question_once_then_moves_on():
    state, q = _state(), _q("experience", "number")
    first = _say(state, q, "quite a lot")
    assert first["step"] == "fallback_question"
    assert first["question_text"] == FALLBACK_QUESTIONS["experience"]
    assert _say(state, q, "quite a lot")["action"] == "skip_not_captured"


def test_the_same_non_answer_twice_is_not_pushed_a_third_time():
    state, q = _state(), _q("notice_period", "duration")
    assert _say(state, q, "I don't know")["action"] == "recover"
    assert _say(state, q, "I don't know")["action"] == "skip_not_captured"


def test_off_topic_is_redirected_once():
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, "I really enjoy cricket and the weather has been lovely lately")
    assert decision["step"] == "redirect_and_re_ask"


def test_a_cut_off_answer_is_asked_to_be_finished():
    state, q = _state(), _q("experience", "number")
    answer, _ = safe_build_answer(
        transcript_id="t", candidate_id="c", job_id="j", question_id=q["id"], raw_text="I have been working for",
        expected_answer_type="number", category="experience", partial=True,
    )
    assert decide_next_action(state, q, answer)["step"] == "let_them_finish"


# ---------- follow-ups ----------

def test_a_city_statement_gets_one_follow_up_then_is_accepted():
    state, q = _state(), _q("location")
    first = _say(state, q, "I'm in Bangalore right now")
    assert first["action"] == "follow_up"
    assert first["step"] == "confirm_location"
    assert _say(state, q, "I'm in Bangalore right now")["action"] == "accept"


def test_an_unclear_reply_to_a_follow_up_keeps_the_first_answer():
    state, q = _state(), _q("location")
    _say(state, q, "I'm in Bangalore right now")
    decision = _say(state, q, "hmm")
    assert decision["action"] == "accept"
    assert q["id"] in state["captured"]


def test_follow_ups_stop_at_the_call_limit():
    state = new_call_state(QUESTIONS, limits={"follow_ups_per_call": 0})
    assert _say(state, _q("location"), "I'm in Bangalore right now")["action"] == "accept"


def test_missing_required_skills_trigger_a_skills_follow_up():
    state, q = _state(), _q("skills", "list")
    answer, _ = safe_build_answer(
        transcript_id="t", candidate_id="c", job_id="j", question_id=q["id"], raw_text="I use Excel",
        expected_answer_type="list", category="skills", canonical_skills=SKILLS,
    )
    decision = decide_next_action(state, q, answer, context={"required_skills_missing": ["Power BI"]})
    assert decision["action"] == "follow_up"
    assert decision["step"] == "ask_missing_skill"


# ---------- ending the call ----------

@pytest.mark.parametrize("text,expected", [
    ("this is not a good time, call me later", "bad_time"),
    ("I'm in a meeting right now", "bad_time"),
    ("please stop calling me", "asked_to_stop"),
    ("don't call me again", "asked_to_stop"),
    ("I'm not interested in relocating", None),
    ("seven years", None),
    (None, None),
])
def test_end_requests_are_recognised_only_when_explicit(text, expected):
    assert detect_end_request(text) == expected


def test_a_bad_time_ends_the_call_politely_and_retries_later():
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, "sorry this is not a good time")
    assert decision["action"] == "end_call"
    assert decision["end_reason"] == "bad_time"
    assert decision["retry_later"] is True
    assert state["ended"] == "bad_time"


def test_asking_to_stop_ends_the_call_without_an_automatic_retry():
    state, q = _state(), _q("experience", "number")
    decision = _say(state, q, "please stop calling me")
    assert decision["end_reason"] == "asked_to_stop"
    assert decision["retry_later"] is False


def test_three_unanswered_questions_in_a_row_end_the_call():
    state = _state()
    mandatory = [q for q in QUESTIONS if q["mandatory"]][:3]
    last = None
    for q in mandatory:
        for _ in range(4):
            last = _say(state, q, None)
            if last["action"] in ("skip_not_captured", "end_call"):
                break
    assert last["action"] == "end_call"
    assert last["end_reason"] == "line_trouble"


def test_one_good_answer_resets_the_failed_in_a_row_count():
    state = _state()
    first, second = [q for q in QUESTIONS if q["mandatory"]][:2]
    for q in (first, second):
        for _ in range(4):
            if _say(state, q, None)["action"] == "skip_not_captured":
                break
    assert state["failed_in_a_row"] == 2
    _say(state, _q("experience", "number"), "seven years")
    assert state["failed_in_a_row"] == 0


# ---------- safety fallbacks ----------

def test_the_flow_always_stops_even_if_the_candidate_never_stops_talking():
    state = _state()
    q = _q("experience", "number")
    for _ in range(DEFAULT_LIMITS["max_prompts_per_call"] + 5):
        decision = _say(state, q, "what do you mean?")
        if decision["action"] == "end_call":
            break
    assert state["ended"] is not None


def test_an_unknown_answer_shape_does_not_crash_the_flow():
    state, q = _state(), _q("experience", "number")
    decision = decide_next_action(state, q, {"intent": "something_new", "raw_text": "x"})
    assert decision["action"] in ("skip_not_captured", "end_call")


def test_a_malformed_answer_does_not_crash_the_flow():
    state, q = _state(), _q("experience", "number")
    decision = decide_next_action(state, q, None)
    assert decision["action"] in ("skip_not_captured", "end_call")


def test_limits_are_configurable():
    state = new_call_state(QUESTIONS, limits={"attempts_mandatory": 1})
    q = _q("experience", "number")
    assert _say(state, q, "quite a lot")["action"] == "skip_not_captured"


# ---------- call-level retry (PRD Phase 3 / 29) ----------

def test_an_unattended_call_is_retried_after_one_hour():
    plan = plan_call_retry("not_answered", attempts_so_far=1, now=datetime(2026, 11, 30, 11, 0))
    assert plan["call_status"] == "Missed"
    assert plan["retry"] is True
    assert plan["retry_at"] == "2026-11-30T12:00"


def test_a_retry_that_would_land_after_office_hours_waits_for_the_next_morning():
    plan = plan_call_retry("not_answered", attempts_so_far=1, now=datetime(2026, 11, 30, 17, 30))
    assert plan["retry_at"] == "2026-12-01T10:00"


def test_a_retry_before_office_hours_waits_for_the_window_to_open():
    plan = plan_call_retry("not_answered", attempts_so_far=1, now=datetime(2026, 11, 30, 7, 0))
    assert plan["retry_at"] == "2026-11-30T10:00"


def test_retries_stop_at_the_configured_maximum():
    plan = plan_call_retry("not_answered", attempts_so_far=3, now=datetime(2026, 11, 30, 11, 0))
    assert plan["retry"] is False
    assert "limit" in plan["reason"]
    allowed = plan_call_retry("not_answered", attempts_so_far=3, now=datetime(2026, 11, 30, 11, 0),
                              limits={"max_call_attempts": 5})
    assert allowed["retry"] is True


@pytest.mark.parametrize("reason,status,retry", [
    ("completed", "Answered", False),
    ("bad_time", "Answered", True),
    ("asked_to_stop", "Answered", False),
    ("line_trouble", "Failed", True),
    ("line_dropped", "Failed", True),
    ("not_answered", "Missed", True),
])
def test_each_way_a_call_can_end_has_a_status_and_a_retry_rule(reason, status, retry):
    plan = plan_call_retry(reason, attempts_so_far=1, now=datetime(2026, 11, 30, 11, 0))
    assert plan["call_status"] == status
    assert plan["retry"] is retry


def test_the_retry_call_only_asks_what_is_still_missing():
    state = _state()
    _say(state, _q("experience", "number"), "seven years")
    _say(state, _q("salary"), "I would prefer not to say")
    for _ in range(4):
        _say(state, _q("notice_period", "duration"), None)
    remaining = [q["id"] for q in questions_for_retry(state, QUESTIONS)]
    assert _q("experience", "number")["id"] not in remaining   # answered: kept
    assert _q("salary")["id"] not in remaining                 # declined: respected
    assert _q("notice_period", "duration")["id"] in remaining  # not captured: asked again
    assert len(remaining) == len(QUESTIONS) - 2


# ---------- one whole call through the real pipeline ----------

def test_a_messy_call_end_to_end():
    state = _state()
    transcript = [
        ("experience", "number", "[inaudible]", "recover", "ask_to_repeat"),
        ("experience", "number", "about seven years", "accept", None),
        ("location", "yes_no", "I'm in Bangalore right now", "follow_up", "confirm_location"),
        ("location", "yes_no", "haan ji, I can relocate", "accept", None),
        ("salary", "currency", "pandrah lakh", "accept", None),
        ("notice_period", "duration", None, "recover", "gentle_check"),
        ("notice_period", "duration", "do mahine", "accept", None),
    ]
    for category, kind, said, action, step in transcript:
        decision = _say(state, _q(category, kind), said)
        assert decision["action"] == action, (said, decision)
        assert decision["step"] == step, (said, decision)
    assert state["ended"] is None
    assert state["failed_in_a_row"] == 0
    assert len(questions_for_retry(state, QUESTIONS)) == len(QUESTIONS) - 4