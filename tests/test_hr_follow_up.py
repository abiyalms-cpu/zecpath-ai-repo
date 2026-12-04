import copy
import json

import pytest

from interview_ai.hr_answer_analysis import (
    CONFIDENT_ANSWER_WORDS, MIN_ANSWER_WORDS, QUALITIES, WEAK_QUALITIES, analyze_answer,
)
from interview_ai.hr_follow_up_engine import (
    ADAPTIVE_LIMITS, TRIGGER_ORDER, ask_follow_up, decide_follow_up, record_follow_up_reply,
    start_adaptive_tracking, summarize_follow_ups,
)
from interview_ai.hr_follow_up_prompts import FOLLOW_UP_PROMPTS, TRIGGER_KEYS, TRIGGERS, prompt_for
from interview_ai.hr_interview_state import (
    advance, new_interview_state, record_follow_up_response, record_response,
)
from interview_ai.hr_question_builder import build_hr_question_bank, build_hr_question_bank_for_candidate
from interview_ai.hr_question_templates import SLOTS

INCOMPLETE = "I started at a small startup."
VAGUE = "It depends on the situation and I am not sure what to say about it really"
NO_EXAMPLE = "I am a hard working person who likes to learn new things and help the people around me"
SIMPLE = "I built a small billing app in my final year project with two friends"
CONFIDENT = ("In my first job I built the billing service for a startup with three developers, "
             "and I handled the database design and the testing, which taught me to plan before coding.")

SAMPLES = {"incomplete": INCOMPLETE, "vague": VAGUE, "no_example": NO_EXAMPLE,
           "simple": SIMPLE, "confident": CONFIDENT}


def _setup(limits=None):
    bank = build_hr_question_bank("Software Engineer", "experienced", "technical", job_id="sde_ii")
    questions = bank["questions"]
    state = start_adaptive_tracking(new_interview_state(questions, "iv1", "rohan_mehta.docx", "sde_ii"), limits)
    return questions, state


def _q(questions, slot):
    return next(q for q in questions if q["slot"] == slot)


def _answer(state, question, text):
    record_response(state, question, text)
    return ask_follow_up(state, question)


# ---------- reading an answer ----------

def test_the_qualities_are_the_six_groups_and_three_of_them_are_weak():
    assert QUALITIES == ["none", "incomplete", "vague", "no_example", "simple", "confident"]
    assert WEAK_QUALITIES == ("none", "incomplete", "vague")


@pytest.mark.parametrize("quality,text", list(SAMPLES.items()))
def test_each_sample_answer_gets_its_group_and_a_reason(quality, text):
    result = analyze_answer(text)
    assert result["quality"] == quality
    assert result["reasons"] and all(isinstance(r, str) for r in result["reasons"])


@pytest.mark.parametrize("status", ["no_answer", "unreadable"])
def test_an_answer_that_was_not_readable_is_none(status):
    assert analyze_answer("some leftover text", status=status)["quality"] == "none"


def test_empty_and_missing_text_is_none():
    assert analyze_answer(None)["quality"] == "none"
    assert analyze_answer("")["quality"] == "none"


def test_the_word_limits_decide_incomplete_and_confident():
    seven = "I built a billing app last year"
    assert len(seven.split()) < MIN_ANSWER_WORDS and analyze_answer(seven)["quality"] == "incomplete"
    padded = SIMPLE
    assert len(padded.split()) >= MIN_ANSWER_WORDS and analyze_answer(padded)["quality"] == "simple"
    assert len(CONFIDENT.split()) >= CONFIDENT_ANSWER_WORDS and analyze_answer(CONFIDENT)["quality"] == "confident"


def test_a_vague_phrase_beside_a_real_example_is_not_vague():
    text = "I worked on a few projects, for example a billing app in my final year with two friends"
    assert analyze_answer(text)["quality"] != "vague"


def test_two_hedges_without_an_example_make_an_answer_vague():
    text = "I think maybe I am good at working with people around me in most cases"
    result = analyze_answer(text)
    assert result["quality"] == "vague" and result["hedge_count"] >= 2


def test_a_number_counts_as_something_concrete():
    assert analyze_answer("My team had 5 people and we shipped on time every single month")["has_example"] is True


def test_one_hedge_keeps_a_long_answer_from_being_confident():
    text = CONFIDENT.replace("In my first job", "I think in my first job")
    assert analyze_answer(text)["quality"] == "simple"


def test_a_lot_of_filler_words_keeps_a_long_answer_from_being_confident():
    raw = "um " * 14 + CONFIDENT
    result = analyze_answer(CONFIDENT, raw_text=raw)
    assert result["hesitation"] == "high" and result["quality"] == "simple"


# ---------- the triggers and prompts ----------

def test_the_four_triggers_cover_the_brief():
    assert TRIGGER_KEYS == ["clarification", "example", "deepening", "scenario"]
    assert TRIGGERS["scenario"]["difficulty"] == "harder"
    assert TRIGGERS["deepening"]["difficulty"] == "deeper"
    assert TRIGGERS["clarification"]["difficulty"] == "easier"


def test_prompts_exist_for_exactly_the_slots_that_take_a_follow_up():
    takes_follow_up = [s["slot"] for s in SLOTS if s["follow_up"]["allowed"]]
    assert sorted(FOLLOW_UP_PROMPTS) == sorted(takes_follow_up)
    for slot in SLOTS:
        if not slot["follow_up"]["allowed"]:
            assert prompt_for(slot["slot"], "clarification") is None


def test_every_slot_has_all_four_prompts_and_none_repeat():
    every_prompt = []
    for slot, prompts in FOLLOW_UP_PROMPTS.items():
        assert list(prompts) == TRIGGER_KEYS, slot
        every_prompt.extend(prompts.values())
    assert all(p.strip().endswith(("?", ".")) for p in every_prompt)
    assert len(every_prompt) == len(set(every_prompt))


def test_unknown_slot_or_trigger_gives_no_prompt():
    assert prompt_for("nope", "clarification") is None
    assert prompt_for("career_journey_01", "nope") is None


def test_prompts_stay_off_protected_topics():
    banned = ("age", "married", "marital", "children", "kids", "pregnan", "religion", "caste", "health", "disab")
    for prompts in FOLLOW_UP_PROMPTS.values():
        for prompt in prompts.values():
            words = prompt.lower().replace("?", " ").replace(",", " ").replace(".", " ").split()
            for term in banned:
                assert not any(w == term or (len(term) > 3 and w.startswith(term)) for w in words), (prompt, term)


def test_the_trigger_order_covers_every_readable_quality_with_known_triggers():
    assert set(TRIGGER_ORDER) == set(QUALITIES) - {"none"}
    for order in TRIGGER_ORDER.values():
        assert order and all(t in TRIGGERS for t in order)


# ---------- the decision tree: which trigger for which answer ----------

@pytest.mark.parametrize("quality,trigger", [
    ("incomplete", "clarification"), ("vague", "clarification"), ("no_example", "example"),
    ("simple", "deepening"), ("confident", "scenario"),
])
def test_each_kind_of_answer_gets_its_trigger(quality, trigger):
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    decision = _answer(state, question, SAMPLES[quality])
    assert decision["ask"] is True
    assert decision["quality"] == quality and decision["trigger"] == trigger
    assert decision["prompt"] == prompt_for("career_journey_01", trigger)
    assert decision["difficulty"] == TRIGGERS[trigger]["difficulty"]
    assert decision["reason"]


def test_simple_answers_get_a_deeper_probe_and_confident_ones_a_scenario():
    questions, state = _setup()
    simple = _answer(state, _q(questions, "career_journey_01"), SIMPLE)
    confident = _answer(state, _q(questions, "strengths_weaknesses_01"), CONFIDENT)
    assert (simple["trigger"], simple["difficulty"]) == ("deepening", "deeper")
    assert (confident["trigger"], confident["difficulty"]) == ("scenario", "harder")


def test_the_follow_up_is_stored_waiting_for_its_reply():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    decision = _answer(state, question, INCOMPLETE)
    entry = state["responses"][question["id"]]["follow_ups"][0]
    assert entry == {"prompt": decision["prompt"], "raw_text": None,
                     "trigger": "clarification", "difficulty": "easier"}
    assert state["follow_ups_used"] == 1


def test_a_vague_answer_that_becomes_clear_moves_on_to_a_scenario_not_a_second_clarification():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    assert _answer(state, question, VAGUE)["trigger"] == "clarification"
    record_follow_up_reply(state, question, CONFIDENT)
    second = ask_follow_up(state, question)
    assert second["ask"] is True and second["trigger"] == "scenario"


def test_a_reply_that_is_still_weak_gets_an_example_prompt_next():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, VAGUE)
    record_follow_up_reply(state, question, "Well, it is hard to say anything about it, I am not sure at all really")
    second = ask_follow_up(state, question)
    assert second["ask"] is True and second["trigger"] == "example"


def test_the_decision_for_a_second_follow_up_reads_the_reply_not_the_first_answer():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, SIMPLE)           # deepening
    record_follow_up_reply(state, question, NO_EXAMPLE)
    decision = decide_follow_up(state, question)
    assert decision["quality"] == "no_example"


# ---------- the gates ----------

def test_the_engine_must_be_started_first():
    bank = build_hr_question_bank("Software Engineer", "experienced", "technical", job_id="sde_ii")
    state = new_interview_state(bank["questions"], "iv1", "c", "j")
    with pytest.raises(ValueError):
        ask_follow_up(state, bank["questions"][1])


def test_starting_twice_keeps_what_is_already_tracked():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    start_adaptive_tracking(state)
    assert len(state["adaptive"]["decisions"]) == 1


def test_each_reason_for_no_follow_up_is_reported():
    questions, state = _setup(limits={"follow_ups_per_question": 1})
    journey, intro = _q(questions, "career_journey_01"), _q(questions, "self_introduction_01")

    assert decide_follow_up(state, journey)["reason"] == "no answer has been recorded yet"

    assert _answer(state, intro, "I am a developer.")["reason"] == "this question does not take a follow-up"

    assert _answer(state, journey, None)["reason"] == "there is no readable answer to follow up on"
    assert _answer(state, journey, "[inaudible]")["reason"] == "there is no readable answer to follow up on"

    record_response(state, journey, INCOMPLETE)
    assert ask_follow_up(state, journey)["ask"] is True
    assert decide_follow_up(state, journey)["reason"] == "a follow-up is still waiting for its reply"

    record_follow_up_reply(state, journey, "I learned a lot there")
    assert decide_follow_up(state, journey)["reason"] == "the follow-up limit for this question is reached"


def test_two_follow_ups_per_question_by_default():
    assert ADAPTIVE_LIMITS["follow_ups_per_question"] == 2
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    record_follow_up_reply(state, question, "I wrote some code there")
    assert ask_follow_up(state, question)["ask"] is True
    record_follow_up_reply(state, question, "mostly backend work")
    assert ask_follow_up(state, question)["reason"] == "the follow-up limit for this question is reached"
    assert len(state["responses"][question["id"]]["follow_ups"]) == 2


def test_the_interview_wide_follow_up_limit_is_respected():
    questions, state = _setup(limits={"follow_ups_per_interview": 1, "ease_off_after_weak_answers": 99})
    first = _answer(state, _q(questions, "career_journey_01"), INCOMPLETE)
    second = _answer(state, _q(questions, "strengths_weaknesses_01"), INCOMPLETE)
    assert first["ask"] is True
    assert second["ask"] is False and second["reason"] == "the follow-up limit for this interview is reached"


def test_silence_in_reply_to_a_follow_up_ends_the_probing():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    entry = record_follow_up_reply(state, question, None)
    assert entry["status"] == "no_answer" and entry["raw_text"] is None
    assert ask_follow_up(state, question)["reason"] == "there is no readable answer to follow up on"


def test_deciding_changes_nothing_in_the_state():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    record_response(state, question, INCOMPLETE)
    before = copy.deepcopy(state)
    decide_follow_up(state, question)
    assert state == before


# ---------- not repeating ----------

def test_the_same_trigger_is_never_used_twice_on_one_question():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    record_follow_up_reply(state, question, "I did some work there")
    second = ask_follow_up(state, question)
    triggers = [f["trigger"] for f in state["responses"][question["id"]]["follow_ups"]]
    assert second["ask"] and len(triggers) == len(set(triggers)) == 2


def test_the_same_trigger_is_not_repeated_on_one_question_even_if_the_prompt_log_is_lost():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    state["adaptive"]["used_prompts"] = []      # only the per-question record is left to stop a repeat
    record_follow_up_reply(state, question, "I did some work there")
    second = ask_follow_up(state, question)
    assert second["ask"] is True and second["trigger"] == "example"


def test_an_example_is_not_asked_for_when_the_candidate_already_gave_one():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    first = _answer(state, question, "I built an app")          # short, but concrete
    assert first["trigger"] == "clarification"
    record_follow_up_reply(state, question, "It was small")     # still short
    second = ask_follow_up(state, question)
    assert second["ask"] is False
    assert "the candidate already gave one" in second["reason"]


def test_a_prompt_already_asked_in_the_interview_is_not_asked_again(monkeypatch):
    questions, state = _setup()
    same = FOLLOW_UP_PROMPTS["career_journey_01"]["clarification"]
    monkeypatch.setitem(FOLLOW_UP_PROMPTS["career_goals_01"], "clarification", same)
    assert _answer(state, _q(questions, "career_journey_01"), INCOMPLETE)["prompt"] == same
    second = _answer(state, _q(questions, "career_goals_01"), INCOMPLETE)
    assert second["ask"] is True
    assert second["prompt"] != same and second["trigger"] == "example"


def test_the_same_kind_of_follow_up_is_not_used_three_times_in_a_row():
    questions, state = _setup(limits={"ease_off_after_weak_answers": 99})
    triggers = [_answer(state, _q(questions, slot), INCOMPLETE)["trigger"]
                for slot in ("career_journey_01", "strengths_weaknesses_01", "strengths_weaknesses_02")]
    assert triggers == ["clarification", "clarification", "example"]


def test_no_prompt_appears_twice_in_a_whole_interview():
    for text in (INCOMPLETE, VAGUE, NO_EXAMPLE, SIMPLE, CONFIDENT):
        questions, state = _setup(limits={"ease_off_after_weak_answers": 99})
        for question in questions:
            record_response(state, question, text)
            if ask_follow_up(state, question)["ask"]:
                record_follow_up_reply(state, question, text)
                ask_follow_up(state, question)
            advance(state, questions)
        prompts = state["adaptive"]["used_prompts"]
        assert prompts and len(prompts) == len(set(prompts)), text


# ---------- easing off ----------

def test_after_two_weak_answers_in_a_row_the_engine_stops_pressing():
    questions, state = _setup()
    assert _answer(state, _q(questions, "career_journey_01"), INCOMPLETE)["ask"] is True
    assert _answer(state, _q(questions, "strengths_weaknesses_01"), VAGUE)["ask"] is True
    third = _answer(state, _q(questions, "strengths_weaknesses_02"), INCOMPLETE)
    assert third["ask"] is False and third["reason"].startswith("easing off")


def test_a_good_answer_in_between_resets_the_count():
    questions, state = _setup()
    _answer(state, _q(questions, "career_journey_01"), INCOMPLETE)
    _answer(state, _q(questions, "strengths_weaknesses_01"), CONFIDENT)
    assert _answer(state, _q(questions, "strengths_weaknesses_02"), INCOMPLETE)["ask"] is True


def test_questions_that_take_no_follow_up_do_not_break_or_count_in_the_streak():
    questions, state = _setup()
    _answer(state, _q(questions, "teamwork_culture_fit_02"), INCOMPLETE)
    _answer(state, _q(questions, "career_goals_01"), INCOMPLETE)
    _answer(state, _q(questions, "availability_commitment_01"), "Two months")
    _answer(state, _q(questions, "availability_commitment_02"), "No.")
    decision = _answer(state, _q(questions, "role_fit_01"), INCOMPLETE)
    assert decision["ask"] is False and decision["reason"].startswith("easing off")


def test_the_ease_off_point_can_be_changed():
    questions, state = _setup(limits={"ease_off_after_weak_answers": 1})
    _answer(state, _q(questions, "career_journey_01"), INCOMPLETE)
    assert _answer(state, _q(questions, "strengths_weaknesses_01"), INCOMPLETE)["ask"] is False


# ---------- recording replies and the state ----------

def test_a_reply_is_stored_beside_the_first_answer_with_the_original_words_untouched():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    said = "um, I built the, like, billing service for the startup"
    entry = record_follow_up_reply(state, question, said)
    response = state["responses"][question["id"]]
    assert response["raw_text"] == INCOMPLETE
    assert entry["raw_text"] == said
    assert "um" not in entry["normalized_text"].split()
    assert entry["status"] == "answered" and entry["word_count"] > 0


def test_a_reply_that_cannot_be_read_is_recorded_as_unreadable():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    entry = record_follow_up_reply(state, question, "[inaudible]")
    assert entry["status"] == "unreadable" and entry["edge_case"] == "unintelligible"


def test_a_reply_with_no_follow_up_waiting_is_an_error():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    record_response(state, question, INCOMPLETE)
    with pytest.raises(ValueError):
        record_follow_up_reply(state, question, "anything")
    ask_follow_up(state, question)
    record_follow_up_reply(state, question, "first reply")
    with pytest.raises(ValueError):
        record_follow_up_reply(state, question, "a second reply")


def test_a_reply_stored_the_day_33_way_is_still_read():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, INCOMPLETE)
    record_follow_up_response(state, question, CONFIDENT)       # the Day 33 function, raw text only
    decision = decide_follow_up(state, question)
    assert decision["quality"] == "confident" and decision["trigger"] == "scenario"


def test_every_decision_is_logged_with_its_reason_and_the_state_stays_json_friendly():
    questions, state = _setup()
    _answer(state, _q(questions, "self_introduction_01"), "I am a developer.")
    _answer(state, _q(questions, "career_journey_01"), INCOMPLETE)
    log = state["adaptive"]["decisions"]
    assert [d["ask"] for d in log] == [False, True]
    assert all(d["reason"] for d in log)
    assert json.loads(json.dumps(state)) == state


def test_the_tracking_remembers_triggers_prompts_and_the_first_answers_quality():
    questions, state = _setup()
    question = _q(questions, "career_journey_01")
    _answer(state, question, VAGUE)
    tracking = state["adaptive"]["questions"][question["id"]]
    assert tracking == {"first_quality": "vague", "triggers_used": ["clarification"]}
    assert state["adaptive"]["used_prompts"] == [prompt_for("career_journey_01", "clarification")]


def test_the_summary_counts_by_trigger():
    questions, state = _setup()
    _answer(state, _q(questions, "self_introduction_01"), "I am a developer.")
    _answer(state, _q(questions, "career_journey_01"), CONFIDENT)
    _answer(state, _q(questions, "strengths_weaknesses_01"), SIMPLE)
    assert summarize_follow_ups(state) == {
        "asked": 2, "by_trigger": {"clarification": 0, "example": 0, "deepening": 1, "scenario": 1},
        "not_asked": 1,
    }


def test_a_whole_interview_with_a_real_candidate_stays_within_the_limits():
    bank = build_hr_question_bank_for_candidate("rohan_mehta.docx", "sde_ii")
    questions = bank["questions"]
    state = start_adaptive_tracking(new_interview_state(questions, "iv1", "rohan_mehta.docx", "sde_ii"))
    answers = [CONFIDENT, INCOMPLETE, SIMPLE, VAGUE, NO_EXAMPLE, CONFIDENT, SIMPLE, "Two months", "No.", INCOMPLETE, SIMPLE]
    for question, text in zip(questions, answers):
        record_response(state, question, text)
        if ask_follow_up(state, question)["ask"]:
            record_follow_up_reply(state, question, SIMPLE)
            ask_follow_up(state, question)
        advance(state, questions)
    limits = state["adaptive"]["limits"]
    assert state["status"] == "completed"
    assert 0 < state["follow_ups_used"] <= limits["follow_ups_per_interview"]
    for response in state["responses"].values():
        assert len(response["follow_ups"]) <= limits["follow_ups_per_question"]
    assert summarize_follow_ups(state)["asked"] == state["follow_ups_used"]
    assert json.loads(json.dumps(state)) == state