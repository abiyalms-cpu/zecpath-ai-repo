import json

import pytest

from interview_ai.hr_categories import (
    CATEGORIES, CATEGORY_KEYS, CLOSING_SCRIPT, OPENING_SCRIPT, PHASE_KEYS, PHASES, category_label, phase_of,
)
from interview_ai.hr_interview_state import (
    DEFAULT_LIMITS, advance, current_question, follow_up_eligibility, new_interview_state,
    record_follow_up_response, record_response, start_follow_up, summarize,
)
from interview_ai.hr_question_builder import (
    LEVEL_CUTOFF_MONTHS, build_hr_question_bank, build_hr_question_bank_for_candidate,
    experience_level_from_months, questions_in_order, resolve_variant, role_type_for_job,
)
from interview_ai.hr_question_templates import LEVELS, ROLE_TYPES, SLOTS

COMBOS = [(level, role_type) for level in LEVELS for role_type in ROLE_TYPES]


def _bank(level="experienced", role_type="technical", job_id="sde_ii"):
    return build_hr_question_bank("Software Engineer", level, role_type, job_id=job_id)


def _state(bank=None):
    bank = bank or _bank()
    return bank["questions"], new_interview_state(bank["questions"], "iv1", "rohan_mehta.docx", "sde_ii")


def _question(bank, slot):
    return next(q for q in bank["questions"] if q["slot"] == slot)


# ---------- categories and phases ----------

def test_the_brief_names_six_categories_and_a_seventh_covers_role_questions():
    assert CATEGORY_KEYS[:6] == [
        "self_introduction", "career_journey", "strengths_weaknesses",
        "teamwork_culture_fit", "career_goals", "availability_commitment",
    ]
    assert CATEGORY_KEYS[6] == "role_fit"


def test_the_four_phases_come_in_the_briefs_order():
    assert PHASE_KEYS == ["introduction", "core_hr", "role_based_evaluation", "closing"]
    assert [p["order"] for p in PHASES] == [1, 2, 3, 4]


def test_every_category_belongs_to_a_known_phase_and_none_to_closing():
    for category in CATEGORIES:
        assert category["phase"] in PHASE_KEYS
        assert category["phase"] != "closing"  # closing is a fixed goodbye, no questions


def test_category_and_phase_lookups():
    assert category_label("career_goals") == "Career goals"
    assert category_label("nope") is None
    assert phase_of("self_introduction") == "introduction"
    assert phase_of("teamwork_culture_fit") == "core_hr"
    assert phase_of("role_fit") == "role_based_evaluation"
    assert phase_of("nope") is None


def test_the_opening_and_closing_lines_exist():
    assert OPENING_SCRIPT.strip() and CLOSING_SCRIPT.strip()


# ---------- templates ----------

def test_every_slot_has_a_default_variant():
    for slot in SLOTS:
        assert any(v["level"] is None and v["role_type"] is None for v in slot["variants"]), slot["slot"]


def test_slot_ids_are_unique_and_follow_the_category_order():
    ids = [s["slot"] for s in SLOTS]
    assert len(ids) == len(set(ids))
    positions = [CATEGORY_KEYS.index(s["category"]) for s in SLOTS]
    assert positions == sorted(positions)


def test_every_slot_resolves_to_exactly_one_variant_for_every_combination():
    for slot in SLOTS:
        for level, role_type in COMBOS:
            assert resolve_variant(slot, level, role_type)["text"]


def test_a_slot_with_two_equally_specific_matches_is_an_error():
    broken = {"slot": "x", "variants": [
        {"text": "a", "level": None, "role_type": None},
        {"text": "b", "level": "fresher", "role_type": None},
        {"text": "c", "level": "fresher", "role_type": None},
    ]}
    with pytest.raises(ValueError):
        resolve_variant(broken, "fresher", "technical")


def test_a_slot_with_no_matching_variant_is_an_error():
    broken = {"slot": "x", "variants": [{"text": "a", "level": "fresher", "role_type": None}]}
    with pytest.raises(ValueError):
        resolve_variant(broken, "experienced", "technical")


def test_the_most_specific_variant_wins_over_the_default():
    slot = next(s for s in SLOTS if s["slot"] == "teamwork_culture_fit_01")
    assert resolve_variant(slot, "experienced", "technical")["role_type"] == "technical"
    assert resolve_variant(slot, "experienced", "non_technical")["role_type"] == "non_technical"


# ---------- the question bank ----------

@pytest.mark.parametrize("level,role_type", COMBOS)
def test_every_combination_gives_the_same_eleven_slots_in_order(level, role_type):
    questions = _bank(level, role_type)["questions"]
    assert [q["slot"] for q in questions] == [s["slot"] for s in SLOTS]
    assert len(questions) == 11


@pytest.mark.parametrize("level,role_type", COMBOS)
def test_questions_are_complete_and_ready_to_ask(level, role_type):
    for q in _bank(level, role_type)["questions"]:
        assert q["text"].strip()
        assert "{" not in q["text"]  # no unfilled placeholder
        assert q["phase"] in PHASE_KEYS
        assert q["category"] in CATEGORY_KEYS
        assert q["expected_answer_type"] in ("free_text", "duration")
        assert q["language"] == "en"
        assert set(q["follow_up"]) == {"allowed", "prompt"}
        assert q["follow_up"]["allowed"] == bool(q["follow_up"]["prompt"])


def test_question_ids_are_unique_and_carry_the_job():
    ids = [q["id"] for q in _bank()["questions"]]
    assert len(ids) == len(set(ids))
    assert ids[0] == "hr_sde_ii_self_introduction_01"
    assert _bank(job_id=None)["questions"][0]["id"] == "hr_generic_self_introduction_01"


def test_the_role_title_is_filled_in():
    bank = build_hr_question_bank("Sales Executive", "fresher", "non_technical")
    assert "Sales Executive" in _question(bank, "role_fit_01")["text"]


def test_freshers_and_experienced_candidates_get_different_questions():
    fresher, experienced = _bank("fresher"), _bank("experienced")
    for slot in ("self_introduction_01", "career_journey_01", "career_goals_01"):
        assert _question(fresher, slot)["text"] != _question(experienced, slot)["text"]
    assert "studies" in _question(fresher, "career_journey_01")["text"]
    assert "career so far" in _question(experienced, "career_journey_01")["text"]


def test_technical_and_non_technical_roles_get_different_questions():
    technical, other = _bank(role_type="technical"), _bank(role_type="non_technical")
    for slot in ("teamwork_culture_fit_01", "role_fit_02"):
        assert _question(technical, slot)["text"] != _question(other, slot)["text"]
    assert "customer" in _question(other, "teamwork_culture_fit_01")["text"]


def test_questions_that_should_not_change_do_not_change():
    bank_a, bank_b = _bank("fresher", "technical"), _bank("experienced", "non_technical")
    for slot in ("strengths_weaknesses_01", "availability_commitment_01", "availability_commitment_02"):
        assert _question(bank_a, slot)["text"] == _question(bank_b, slot)["text"]


def test_each_question_records_which_variant_it_used():
    q = _question(_bank("fresher", "technical"), "career_journey_01")
    assert q["variant"] == {"level": "fresher", "role_type": None}


def test_availability_is_asked_as_a_duration_so_the_day_24_parser_can_read_it():
    assert _question(_bank(), "availability_commitment_01")["expected_answer_type"] == "duration"


def test_questions_stay_off_protected_topics():
    banned = ("age", "married", "marital", "children", "kids", "pregnan", "religion", "caste", "health", "disab")
    for level, role_type in COMBOS:
        for q in _bank(level, role_type)["questions"]:
            words = q["text"].lower().replace("?", " ").replace(",", " ").split()
            for term in banned:
                assert not any(w == term or (len(term) > 3 and w.startswith(term)) for w in words), (q["id"], term)


def test_the_bank_is_json_friendly():
    assert json.loads(json.dumps(_bank()))["role_title"] == "Software Engineer"


def test_questions_in_order_repairs_a_shuffled_bank():
    bank = _bank()
    bank["questions"] = list(reversed(bank["questions"]))
    assert [q["slot"] for q in questions_in_order(bank)] == [s["slot"] for s in SLOTS]


@pytest.mark.parametrize("level,role_type", [
    (None, "technical"), ("senior", "technical"), ("fresher", None), ("fresher", "creative"),
])
def test_a_missing_or_unknown_level_or_role_type_raises(level, role_type):
    with pytest.raises(ValueError):
        build_hr_question_bank("Software Engineer", level, role_type)


# ---------- working out the level and the role type ----------

@pytest.mark.parametrize("months,expected", [
    (0, "fresher"), (4, "fresher"), (LEVEL_CUTOFF_MONTHS - 1, "fresher"),
    (LEVEL_CUTOFF_MONTHS, "experienced"), (34, "experienced"), (None, None),
])
def test_level_comes_from_total_months_and_a_missing_figure_stays_unknown(months, expected):
    assert experience_level_from_months(months) == expected


def test_role_type_follows_the_known_jobs_and_never_guesses():
    assert role_type_for_job("sde_ii") == "technical"
    assert role_type_for_job("mechanical_engineer") == "technical"
    assert role_type_for_job("sales_executive") == "non_technical"
    assert role_type_for_job("hr_manager") == "non_technical"
    assert role_type_for_job("some_new_job") is None


def test_a_real_fresher_and_a_real_experienced_candidate_get_different_banks():
    fresher = build_hr_question_bank_for_candidate("abiyal_ms_fresher_docx.docx", "sde_ii")
    experienced = build_hr_question_bank_for_candidate("rohan_mehta.docx", "sde_ii")
    assert fresher["level"] == "fresher" and experienced["level"] == "experienced"
    assert fresher["role_type"] == experienced["role_type"] == "technical"
    assert fresher["questions"][1]["text"] != experienced["questions"][1]["text"]
    assert fresher["role_title"] == "Software Engineer"


def test_a_job_that_is_not_known_asks_the_caller_to_choose(tmp_path):
    jd_dir = tmp_path
    (jd_dir / "mystery_job.json").write_text('{"title": "Mystery"}', encoding="utf-8")
    with pytest.raises(ValueError):
        build_hr_question_bank_for_candidate("rohan_mehta.docx", "mystery_job", jd_dir=str(jd_dir))


# ---------- the interview state ----------

def test_a_new_state_starts_at_the_first_question_in_the_introduction():
    questions, state = _state()
    assert state["current_index"] == 0
    assert state["phase"] == "introduction"
    assert state["status"] == "in_progress"
    assert state["responses"] == {}
    assert state["question_ids"] == [q["id"] for q in questions]
    assert current_question(state, questions)["slot"] == "self_introduction_01"


def test_the_state_can_be_stored_as_json_and_read_back():
    questions, state = _state()
    record_response(state, questions[0], "I am a backend developer.")
    assert json.loads(json.dumps(state)) == state


def test_an_interview_with_no_questions_is_an_error():
    with pytest.raises(ValueError):
        new_interview_state([], "iv1", "c", "j")


def test_limits_can_be_overridden_and_others_keep_their_defaults():
    questions = _bank()["questions"]
    state = new_interview_state(questions, "iv1", "c", "j", limits={"follow_ups_per_interview": 2})
    assert state["limits"]["follow_ups_per_interview"] == 2
    assert state["limits"]["detailed_answer_words"] == DEFAULT_LIMITS["detailed_answer_words"]


def test_a_readable_answer_is_stored_with_the_original_words_untouched():
    questions, state = _state()
    said = "um, I have been, like, a backend developer for seven years"
    response = record_response(state, questions[0], said)
    assert response["status"] == "answered"
    assert response["raw_text"] == said
    assert "um" not in response["normalized_text"].split()
    assert response["word_count"] > 0
    assert state["responses"][questions[0]["id"]] is response


def test_silence_is_recorded_as_no_answer():
    questions, state = _state()
    for silence in (None, "", "   "):
        assert record_response(state, questions[0], silence)["status"] == "no_answer"


def test_a_line_that_cannot_be_read_is_recorded_as_unreadable_with_the_reason():
    questions, state = _state()
    response = record_response(state, questions[0], "[inaudible]")
    assert response["status"] == "unreadable"
    assert response["edge_case"] == "unintelligible"
    assert response["raw_text"] == "[inaudible]"


def test_low_speech_recognition_confidence_is_recorded_as_unreadable():
    questions, state = _state()
    response = record_response(state, questions[1], "I studied computer science", confidence=0.2)
    assert response["status"] == "unreadable"
    assert response["edge_case"] == "low_confidence"


def test_a_duration_answer_is_parsed_like_in_the_screening_call():
    bank = _bank()
    questions, state = _state(bank)
    question = _question(bank, "availability_commitment_01")
    assert record_response(state, question, "do mahine")["value"] == 60


# ---------- follow-up eligibility ----------

def test_a_short_answer_to_a_question_that_takes_follow_ups_is_eligible():
    bank = _bank()
    _, state = _state(bank)
    question = _question(bank, "career_journey_01")
    record_response(state, question, "I started at a small startup.")
    assert follow_up_eligibility(state, question) == {"eligible": True, "reason": "the answer was short"}


def test_each_reason_for_no_follow_up_is_reported():
    bank = _bank()
    _, state = _state(bank)
    journey = _question(bank, "career_journey_01")
    intro = _question(bank, "self_introduction_01")

    assert follow_up_eligibility(state, journey)["reason"] == "no answer has been recorded yet"

    record_response(state, intro, "I am a developer.")
    assert follow_up_eligibility(state, intro)["reason"] == "this question does not take a follow-up"

    record_response(state, journey, None)
    assert follow_up_eligibility(state, journey)["reason"] == "there is no readable answer to follow up on"

    record_response(state, journey, "[inaudible]")
    assert follow_up_eligibility(state, journey)["reason"] == "there is no readable answer to follow up on"

    long_answer = " ".join(["I worked on many different projects across several teams"] * 4)
    record_response(state, journey, long_answer)
    assert follow_up_eligibility(state, journey)["reason"] == "the answer was already detailed"


def test_only_one_follow_up_per_question_by_default():
    bank = _bank()
    _, state = _state(bank)
    question = _question(bank, "career_journey_01")
    record_response(state, question, "I started at a small startup.")
    assert start_follow_up(state, question) == question["follow_up"]["prompt"]
    assert follow_up_eligibility(state, question)["reason"] == "a follow-up was already asked for this question"
    assert start_follow_up(state, question) is None


def test_the_interview_wide_follow_up_limit_is_respected():
    bank = _bank()
    questions = bank["questions"]
    state = new_interview_state(questions, "iv1", "c", "j", limits={"follow_ups_per_interview": 2})
    asked = 0
    for question in questions:
        record_response(state, question, "Short answer.")
        if start_follow_up(state, question):
            asked += 1
    assert asked == 2
    assert state["follow_ups_used"] == 2
    blocked = [q for q in questions if q["follow_up"]["allowed"]
               and follow_up_eligibility(state, q)["reason"] == "the follow-up limit for this interview is reached"]
    assert blocked


def test_the_follow_up_reply_is_stored_beside_the_first_answer_not_over_it():
    bank = _bank()
    _, state = _state(bank)
    question = _question(bank, "career_journey_01")
    record_response(state, question, "I started at a small startup.")
    start_follow_up(state, question)
    record_follow_up_response(state, question, "I learned to own a service end to end")
    response = state["responses"][question["id"]]
    assert response["raw_text"] == "I started at a small startup."
    assert response["follow_ups"] == [{
        "prompt": question["follow_up"]["prompt"], "raw_text": "I learned to own a service end to end",
    }]


def test_a_follow_up_reply_with_no_follow_up_waiting_is_an_error():
    bank = _bank()
    _, state = _state(bank)
    question = _question(bank, "career_journey_01")
    record_response(state, question, "I started at a small startup.")
    with pytest.raises(ValueError):
        record_follow_up_response(state, question, "anything")
    start_follow_up(state, question)
    record_follow_up_response(state, question, "first reply")
    with pytest.raises(ValueError):
        record_follow_up_response(state, question, "a second reply")


# ---------- moving through the phases ----------

def test_the_interview_moves_through_the_phases_in_order_and_ends_in_closing():
    questions, state = _state()
    seen = [state["phase"]]
    for question in questions:
        assert current_question(state, questions)["id"] == question["id"]
        record_response(state, question, "A reasonable answer for this question.")
        advance(state, questions)
        seen.append(state["phase"])
    assert state["status"] == "completed"
    assert state["phase"] == "closing"
    assert current_question(state, questions) is None
    order = [PHASE_KEYS.index(phase) for phase in seen]
    assert order == sorted(order)
    assert set(seen) == set(PHASE_KEYS)


def test_the_phase_changes_at_the_right_questions():
    questions, state = _state()
    phases = []
    for question in questions:
        phases.append(state["phase"])
        advance(state, questions)
    assert phases[0] == "introduction"
    assert phases[1:9] == ["core_hr"] * 8
    assert phases[9:] == ["role_based_evaluation"] * 2


def test_advancing_a_finished_interview_changes_nothing():
    questions, state = _state()
    for _ in questions:
        advance(state, questions)
    before = json.dumps(state, sort_keys=True)
    advance(state, questions)
    assert json.dumps(state, sort_keys=True) == before


def test_the_summary_counts_what_happened():
    questions, state = _state()
    record_response(state, questions[0], "I am a developer.")
    record_response(state, questions[1], None)
    record_response(state, questions[2], "[inaudible]")
    assert summarize(state) == {
        "answered": 1, "no_answer": 1, "unreadable": 1, "not_reached": 8, "follow_ups_used": 0,
    }