import pytest

from screening_ai.answer_understanding import build_semantic_answer
from screening_ai.evaluation import evaluate, load_labelled_answers, system_label
from screening_ai.sample_report_cases import SAMPLE_CASES
from screening_ai.screening_report import generate_report_from_answers
from screening_ai.screening_scoring import completeness_score, clarity_score, relevance_score
from screening_ai.transcript_normalizer import (
    normalize_currency_answer,
    normalize_duration_answer,
    normalize_number_answer,
    normalize_yes_no_answer,
)
from screening_ai.transcript_processor import process_transcript

SKILLS = ["Excel", "Power BI", "SAP FICO"]
LABELLED = "data/screening_eval/labelled_answers.json"
HOLDOUT = "data/screening_eval/holdout_answers.json"


def _answer(raw_text, expected_answer_type, category):
    record = process_transcript(
        transcript_id="t1", candidate_id="c1", job_id="j1", question_id="q1",
        raw_text=raw_text, expected_answer_type=expected_answer_type,
        canonical_skills=SKILLS if expected_answer_type == "list" else None,
    )
    return build_semantic_answer(record, category, canonical_skills=SKILLS)


# ---------- the evaluation harness itself ----------

def test_labelled_set_is_the_reviewed_70_answers():
    data = load_labelled_answers(LABELLED)
    assert len(data["answers"]) == 70
    assert {a["human_label"] for a in data["answers"]} == {
        "usable", "unclear", "declined", "asked_to_clarify", "off_topic", "silence",
    }


def test_labelled_answers_match_the_human_labels():
    result = evaluate(LABELLED)
    assert result["label_accuracy"] >= 0.95
    assert result["false_rejection_rate"] <= 0.05
    assert result["false_accept_rate"] <= 0.05
    assert result["value_correct"] == result["value_checked"]


def test_holdout_answers_stay_well_above_the_pre_fix_baseline():
    # Before the Day 30 fixes this set scored 32 of 49 (65.3%). It was written
    # and labelled before the fixes, then re-run after.
    result = evaluate(HOLDOUT)
    assert result["total"] == 49
    assert result["label_accuracy"] >= 0.9
    assert result["false_rejection_rate"] <= 0.1


def test_system_label_maps_every_intent_to_a_human_label():
    assert system_label("answered") == "usable"
    assert system_label("vague") == "unclear"
    assert system_label("no_answer") == "silence"
    assert system_label("declined") == "declined"
    assert system_label("clarification_request") == "asked_to_clarify"


# ---------- numbers: experience ----------

@pytest.mark.parametrize("phrase,expected", [
    ("about seven years", 7),
    ("I have around eight years of experience in total", 8),
    ("a little over five years", 5),
    ("six and a half years", 6.5),
    ("eighteen months", 1.5),          # months are not years
    ("two decades", 20),
    ("fresher, no experience", 0),
    ("I've been working for twelve years now", 12),
    ("just started, this is my first job", 0),
    ("um like twenty five years", 25),
])
def test_number_answer_reads_real_phrasings(phrase, expected):
    assert normalize_number_answer(phrase) == {"value": expected, "unparsed": False}


@pytest.mark.parametrize("phrase", ["a few years", "quite a lot", "a couple of years", "one hundred years"])
def test_number_answer_still_refuses_to_guess(phrase):
    assert normalize_number_answer(phrase)["unparsed"] is True


def test_first_job_does_not_turn_a_number_that_was_said_into_zero():
    # a number was said but could not be read, so it stays unparsed -- it is
    # never recorded as 0
    assert normalize_number_answer("this is my first job, two years now")["unparsed"] is True


# ---------- currency: the unit used to be lost ----------

@pytest.mark.parametrize("phrase,expected", [
    ("15 LPA", 1500000),
    ("my ctc is 9.5 LPA", 950000),
    ("20k per month", 20000),
    ("50k a month", 50000),
    ("fifteen lakhs", 1500000),
    ("I expect around eighteen lakhs", 1800000),
    ("around 8 lakhs per annum", 800000),
])
def test_currency_reads_lpa_k_and_spoken_lakhs(phrase, expected):
    assert normalize_currency_answer(phrase)["amount"] == expected


def test_currency_vague_answers_stay_unparsed():
    assert normalize_currency_answer("negotiable")["unparsed"] is True


# ---------- duration ----------

@pytest.mark.parametrize("phrase,expected", [
    ("a month", 30), ("a week", 7), ("I can join next week", 7), ("fifteen days", 15),
])
def test_duration_reads_a_month_a_week_and_next_week(phrase, expected):
    assert normalize_duration_answer(phrase) == {"days": expected, "unparsed": False}


@pytest.mark.parametrize("phrase", ["a couple of months", "a few weeks"])
def test_duration_still_refuses_to_guess(phrase):
    assert normalize_duration_answer(phrase)["unparsed"] is True


# ---------- yes / no ----------

@pytest.mark.parametrize("phrase,expected", [
    ("haan ji", True), ("nahi, not possible", False), ("yes ji", True),
])
def test_yes_no_reads_hindi_yes_and_no(phrase, expected):
    assert normalize_yes_no_answer(phrase) is expected


def test_yes_no_does_not_read_not_sure_as_no():
    # a plain startswith("no") used to turn "not sure" into False
    assert normalize_yes_no_answer("not sure") is None
    assert normalize_yes_no_answer("november") is None


def test_yes_no_conditional_answer_is_not_forced_into_a_value():
    assert normalize_yes_no_answer("not really, but maybe if the package is good") is None
    assert normalize_yes_no_answer("yes but only if it is remote") is None


def test_a_clean_no_with_a_reason_is_still_a_no():
    assert normalize_yes_no_answer("um, no, I would need to relocate") is False


# ---------- intent: the two new kinds ----------

@pytest.mark.parametrize("text,category,kind", [
    ("I would prefer not to say right now", "salary", "currency"),
    ("I would like to discuss that after the interview", "salary", "currency"),
    ("I'd rather not share it at this stage", "salary", "currency"),
])
def test_declining_to_answer_is_its_own_intent(text, category, kind):
    assert _answer(text, kind, category)["intent"] == "declined"


@pytest.mark.parametrize("text,category,kind", [
    ("sorry, what do you mean by total experience?", "experience", "number"),
    ("can you repeat the question?", "location", "yes_no"),
    ("what do you mean", "education", "free_text"),
    ("pardon me", "education", "free_text"),
    ("do you also hire freshers?", "introduction", "free_text"),
])
def test_confusion_is_its_own_intent(text, category, kind):
    assert _answer(text, kind, category)["intent"] == "clarification_request"


def test_a_confused_answer_needs_a_follow_up_but_a_declined_one_does_not():
    assert _answer("what do you mean", "free_text", "education")["needs_follow_up"] is True
    assert _answer("I would prefer not to say", "currency", "salary")["needs_follow_up"] is False


def test_a_real_answer_is_not_mistaken_for_confusion_or_declining():
    assert _answer("around 15 lakhs per annum", "currency", "salary")["intent"] == "answered"
    assert _answer("I worked as an analyst for six years", "free_text", "experience")["intent"] == "answered"


# ---------- intent: fewer good answers wrongly flagged ----------

@pytest.mark.parametrize("text", ["MBA", "B.Tech", "MCA from Anna University", "post graduation in finance"])
def test_short_qualifications_are_complete_education_answers(text):
    assert _answer(text, "free_text", "education")["intent"] == "answered"


@pytest.mark.parametrize("text", ["yes", "graduate", "it's a long story"])
def test_education_answers_that_do_not_say_which_degree_are_unclear(text):
    assert _answer(text, "free_text", "education")["intent"] == "vague"


@pytest.mark.parametrize("text", ["none of these", "Tableau and Python", "I haven't worked with any of those"])
def test_skills_answer_naming_none_of_the_required_skills_is_still_an_answer(text):
    answer = _answer(text, "list", "skills")
    assert answer["intent"] == "answered"
    assert answer["value"] == []


@pytest.mark.parametrize("text", ["I have worked on a lot of things", "I am good at many things", "SAP"])
def test_skills_answer_that_names_nothing_specific_is_unclear(text):
    assert _answer(text, "list", "skills")["intent"] in ("vague", "off_topic")
    assert _answer(text, "list", "skills")["needs_follow_up"] is True


@pytest.mark.parametrize("text", [
    "as per company norms", "whatever is standard in the industry", "I would have to think about it",
])
def test_deflecting_answers_are_vague(text):
    assert _answer(text, "currency" if "norms" in text or "standard" in text else "yes_no",
                   "salary" if "norms" in text or "standard" in text else "location")["intent"] == "vague"


def test_hedged_yes_no_is_vague_not_a_no():
    answer = _answer("not really, but maybe if the package is good", "yes_no", "location")
    assert answer["intent"] == "vague"
    assert answer["value"] is None


def test_a_city_statement_is_an_answer_but_never_recorded_as_yes():
    # whether the city is the job's city is not known here, so no yes/no is guessed
    answer = _answer("I'm in Bangalore right now", "yes_no", "location")
    assert answer["intent"] == "answered"
    assert answer["value"] is None


def test_filler_only_answer_is_silence():
    assert _answer("hmm... uh...", "duration", "notice_period")["intent"] == "no_answer"


# ---------- the two new intents do not break scoring or the report ----------

def test_scoring_handles_declined_and_confused_answers():
    declined = _answer("I would prefer not to say", "currency", "salary")
    confused = _answer("what do you mean", "free_text", "education")
    assert completeness_score(declined) == 0.5
    assert completeness_score(confused) == 0.0
    for answer in (declined, confused):
        assert clarity_score(answer) is None
        assert relevance_score(answer) is None


def test_report_shows_a_declined_salary_as_not_captured_with_the_reason():
    karthik = SAMPLE_CASES[0]
    answers = dict(karthik["answers"])
    answers["financial_analyst_salary_01"] = "I would prefer not to say right now"
    report = generate_report_from_answers(karthik["candidate_id"], karthik["job_id"], answers)
    salary = report["highlights"]["salary_expectation"]
    assert salary["status"] == "not_captured"
    assert salary["reason"] == "candidate chose not to answer"
    assert any("candidate chose not to answer" in line for line in report["missing_data"])


def test_report_shows_a_confused_answer_with_the_reason():
    karthik = SAMPLE_CASES[0]
    answers = dict(karthik["answers"])
    answers["financial_analyst_notice_period_01"] = "sorry, could you repeat that?"
    report = generate_report_from_answers(karthik["candidate_id"], karthik["job_id"], answers)
    availability = report["highlights"]["availability"]
    assert availability["status"] == "not_captured"
    assert availability["reason"] == "candidate asked for the question to be repeated"


# ---------- the Day 28 sample reports: only the one false rejection moved ----------

def test_sample_report_scores_after_the_day_30_changes():
    expected = {
        "karthik_subramaniam.docx": 0.9998,
        "priya_nair.docx": 0.9034,
        "divya_menon.docx": 0.7753,  # was 0.7594: "B.Com" used to be marked vague
    }
    for case in SAMPLE_CASES:
        report = generate_report_from_answers(case["candidate_id"], case["job_id"], case["answers"])
        assert round(report["scores"]["screening_score"], 4) == expected[case["candidate_id"]]