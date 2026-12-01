import pytest

from screening_ai.edge_cases import (
    LOW_CONFIDENCE, PROBLEM_REASONS, PROCESSING_ERROR, UNINTELLIGIBLE, UNSUPPORTED_LANGUAGE,
    check_answer, detect_language, hinglish_to_english_units, safe_build_answer, strip_noise_markers,
)

SKILLS = ["Excel", "Power BI", "SAP FICO"]


def _build(raw_text, expected_answer_type, category, **kwargs):
    return safe_build_answer(
        transcript_id="t1", candidate_id="c1", job_id="j1", question_id="q1",
        raw_text=raw_text, expected_answer_type=expected_answer_type, category=category,
        canonical_skills=SKILLS if expected_answer_type == "list" else None, **kwargs,
    )


# ---------- noise markers (poor audio, background noise) ----------

@pytest.mark.parametrize("text,expected,count", [
    ("I have [noise] seven years [static]", "I have seven years", 2),
    ("about (background noise) five years", "about five years", 1),
    ("<inaudible> yes", "yes", 1),
    ("[Unintelligible]", "", 1),
    ("seven years", "seven years", 0),
])
def test_noise_markers_are_removed_and_counted(text, expected, count):
    assert strip_noise_markers(text) == (expected, count)


def test_a_normal_bracket_that_is_not_a_noise_marker_is_left_alone():
    assert strip_noise_markers("I worked at Acme (Pune) for six years") == (
        "I worked at Acme (Pune) for six years", 0,
    )


def test_a_transcript_of_only_noise_is_a_bad_line_not_silence():
    assert check_answer("[inaudible]")["status"] == UNINTELLIGIBLE
    assert check_answer("[noise] [static]")["status"] == UNINTELLIGIBLE


def test_a_noisy_line_with_real_words_is_still_read():
    check = check_answer("I have [noise] about seven years")
    assert check["status"] == "ok"
    assert check["noise_markers"] == 1


def test_low_speech_recognition_confidence_is_not_trusted():
    assert check_answer("seven years", confidence_level=0.3)["status"] == LOW_CONFIDENCE
    assert check_answer("seven years", confidence_level=0.9)["status"] == "ok"


def test_no_confidence_score_means_not_checked_never_failed():
    assert check_answer("seven years", confidence_level=None)["status"] == "ok"


# ---------- missing answers ----------

@pytest.mark.parametrize("text", [None, "", "   ", "...", "???"])
def test_empty_or_punctuation_only_answers_are_silence(text):
    assert check_answer(text)["status"] == "silence"


def test_a_non_text_answer_is_bad_input_not_a_crash():
    assert check_answer(12345)["status"] == "bad_input"
    assert check_answer(["seven", "years"])["status"] == "bad_input"


# ---------- language ----------

def test_plain_english_is_english_and_not_mixed():
    result = detect_language("I have seven years of experience")
    assert result["language"] == "en"
    assert result["mixed"] is False
    assert result["unsupported"] is False


def test_hindi_in_english_letters_is_flagged_as_mixed():
    result = detect_language("mera naam Arun hai aur main sales mein kaam karta hoon")
    assert result["language"] == "hi"
    assert result["mixed"] is True
    assert result["unsupported"] is False


def test_one_stray_hindi_word_is_not_evidence_of_a_language():
    result = detect_language("yes ji I can join in two weeks")
    assert result["hinglish_words"] == []
    assert result["mixed"] is False


@pytest.mark.parametrize("text,script", [
    ("मुझे पांच साल का अनुभव है", "hi"),
    ("எனக்கு ஐந்து வருடம் அனுபவம்", "ta"),
    ("എനിക്ക് അഞ്ച് വർഷം പരിചയം ഉണ്ട്", "ml"),
])
def test_an_answer_only_in_an_indian_script_is_reported_not_guessed(text, script):
    check = check_answer(text)
    assert check["status"] == UNSUPPORTED_LANGUAGE
    assert detect_language(text)["native_script"] == script


def test_native_script_with_english_words_is_mixed_and_still_read():
    check = check_answer("मुझे 5 years का experience है")
    assert check["status"] == "ok"
    assert check["language_mixed"] is True


# ---------- Hindi numbers with units ----------

@pytest.mark.parametrize("text,expected", [
    ("paanch saal", "5 years"),
    ("do mahine", "2 months"),
    ("ek mahina", "1 month"),
    ("dedh saal", "1.5 years"),
    ("15 saal", "15 years"),
    ("teen din", "3 days"),
    ("pandrah lakh", "15 lakhs"),
])
def test_hindi_number_with_unit_becomes_english(text, expected):
    assert hinglish_to_english_units(text) == expected


def test_ordinary_english_is_never_changed():
    assert hinglish_to_english_units("do you know what I do for a living") == (
        "do you know what I do for a living"
    )


@pytest.mark.parametrize("text,kind,category,expected", [
    ("mujhe paanch saal ka experience hai", "number", "experience", 5),
    ("15 saal ka experience", "number", "experience", 15),
    ("मुझे 5 years का experience है", "number", "experience", 5),
    ("main do mahine mein join kar sakta hoon", "duration", "notice_period", 60),
    ("pandrah lakh", "currency", "salary", {"amount": 1500000, "currency": "INR"}),
    ("nahi ji, relocate nahi kar sakta", "yes_no", "location", False),
])
def test_mixed_language_answers_are_read_through_the_real_pipeline(text, kind, category, expected):
    answer, check = _build(text, kind, category)
    assert answer["intent"] == "answered"
    assert answer["value"] == expected
    assert answer["raw_text"] == text  # what the candidate said is never altered


def test_hindi_and_joins_a_skills_list():
    answer, _ = _build("mujhe Excel aur Power BI aata hai", "list", "skills")
    assert answer["value"] == ["Excel", "Power BI"]


# ---------- the safety wrapper ----------

def test_unreadable_answers_come_back_as_normal_answer_objects_with_a_reason():
    for raw, confidence, code in [
        ("[inaudible]", None, UNINTELLIGIBLE),
        ("seven years", 0.2, LOW_CONFIDENCE),
        ("मुझे पांच साल का अनुभव है", None, UNSUPPORTED_LANGUAGE),
    ]:
        answer, check = _build(raw, "number", "experience", confidence_level=confidence)
        assert check["status"] == code
        assert answer["edge_case"] == code
        assert answer["edge_case_reason"] == PROBLEM_REASONS[code]
        assert answer["intent"] == "no_answer"
        assert answer["value"] is None
        assert answer["needs_follow_up"] is True


def test_problem_answers_have_every_key_scoring_and_the_report_read():
    answer, _ = _build("[inaudible]", "number", "experience")
    for key in ("question_id", "category", "expected_answer_type", "intent", "value",
                "normalized_text", "raw_text", "needs_follow_up"):
        assert key in answer


def test_a_readable_answer_is_a_normal_answer_with_no_edge_case():
    answer, check = _build("about seven years", "number", "experience")
    assert check["status"] == "ok"
    assert answer["edge_case"] is None
    assert answer["intent"] == "answered"
    assert answer["value"] == 7


def test_silence_still_goes_down_the_existing_silence_path():
    answer, check = _build(None, "number", "experience")
    assert check["status"] == "silence"
    assert answer["intent"] == "no_answer"
    assert answer["edge_case"] is None


def test_bad_input_does_not_raise():
    answer, check = _build(12345, "number", "experience")
    assert check["status"] == "bad_input"
    assert answer["intent"] == "no_answer"
    assert answer["raw_text"] is None


def test_an_exception_inside_the_pipeline_is_caught(monkeypatch):
    def boom(**kwargs):
        raise RuntimeError("something broke")

    monkeypatch.setattr("screening_ai.edge_cases.process_transcript", boom)
    answer, check = _build("seven years", "number", "experience")
    assert check["status"] == PROCESSING_ERROR
    assert "RuntimeError" in check["detail"]
    assert answer["edge_case"] == PROCESSING_ERROR
    assert answer["intent"] == "no_answer"


def test_the_noise_marker_is_kept_in_raw_text_but_not_given_to_the_parser():
    answer, _ = _build("I have [noise] about seven years", "number", "experience")
    assert answer["value"] == 7
    assert answer["raw_text"] == "I have [noise] about seven years"


def test_day_30_behaviour_is_unchanged_for_clean_english():
    for raw, kind, category, intent in [
        ("what do you mean", "free_text", "education", "clarification_request"),
        ("I would prefer not to say", "currency", "salary", "declined"),
        ("hmm... uh...", "duration", "notice_period", "no_answer"),
    ]:
        answer, check = _build(raw, kind, category)
        assert check["status"] in ("ok", "silence")
        assert answer["intent"] == intent