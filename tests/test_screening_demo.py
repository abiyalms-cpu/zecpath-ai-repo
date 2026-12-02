from datetime import datetime

import pytest

from screening_ai.call_flow import plan_call_retry, questions_for_retry
from screening_ai.edge_cases import safe_process_transcript
from screening_ai.screening_report import generate_report_from_answers, load_question_bank
from screening_demo import (
    CLEAN_CALL, DEMO_NOW, FAILING_CALL, MESSY_CALL, RETRY_CALL, run_demo, simulate_call,
)


@pytest.fixture(scope="module")
def reports():
    return run_demo(verbose=False)


def _questions(call):
    return load_question_bank(call["job_id"])["questions"]


# ---------- the demo runs and its three stories come out right ----------

def test_the_demo_produces_three_reports(reports):
    assert set(reports) == {CLEAN_CALL["title"], MESSY_CALL["title"], RETRY_CALL["title"]}


def test_the_clean_call_has_every_answer_and_nothing_missing(reports):
    report = reports[CLEAN_CALL["title"]]
    assert report["answer_summary"]["answered"] == 10
    assert report["missing_data"] == []


def test_the_messy_call_still_gives_a_useful_report(reports):
    report = reports[MESSY_CALL["title"]]
    # Hindi "aath saal" was read as 8 years, so the contradiction with the
    # six years said earlier is found, not lost
    assert report["highlights"]["experience"]["stated_years"] == 8
    assert any("don't agree" in risk for risk in report["risks"])
    # "do mahine" was read as 60 days
    assert report["highlights"]["availability"] == {"status": "stated", "value": "60 days"}
    # a declined salary is reported as a choice, not as silence
    assert report["highlights"]["salary_expectation"]["reason"] == "candidate chose not to answer"


def test_the_retry_call_fills_in_what_the_failed_call_missed(reports):
    report = reports[RETRY_CALL["title"]]
    assert report["highlights"]["experience"]["stated_years"] == 5
    assert report["highlights"]["availability"]["value"] == "60 days"
    assert report["answer_summary"]["answered"] == 9
    assert len(report["missing_data"]) == 1  # the certification question, silent in both calls


def test_the_demo_prints_the_same_thing_every_time(capsys):
    run_demo()
    first = capsys.readouterr().out
    run_demo()
    second = capsys.readouterr().out
    assert first == second
    assert "no audio was spoken or heard" in first


# ---------- the failing call and the retry ----------

def test_the_failing_call_ends_early_and_is_retried_in_an_hour():
    questions = _questions(FAILING_CALL)
    result = simulate_call(FAILING_CALL, questions, verbose=False)
    assert result["end_reason"] == "line_trouble"
    assert len(result["state"]["captured"]) == 2
    plan = plan_call_retry(result["end_reason"], attempts_so_far=1, now=DEMO_NOW)
    assert plan["call_status"] == "Failed"
    assert plan["retry_at"] == "2026-12-02T12:00"


def test_the_retry_call_only_asks_what_is_still_missing():
    questions = _questions(FAILING_CALL)
    first = simulate_call(FAILING_CALL, questions, verbose=False)
    remaining = questions_for_retry(first["state"], questions)
    assert len(remaining) == len(questions) - 2
    second = simulate_call(RETRY_CALL, remaining, attempt=2, previous_answers=first["final_answers"],
                           verbose=False)
    assert second["end_reason"] is None
    # what the first call captured is kept
    assert first["final_answers"]["digital_marketing_education_01"] == "B.Com"
    assert second["final_answers"]["digital_marketing_education_01"] == "B.Com"


def test_a_skills_follow_up_reply_does_not_wipe_out_the_skills_already_named():
    result = simulate_call(MESSY_CALL, _questions(MESSY_CALL), verbose=False)
    assert "Salesforce" in result["final_answers"]["sales_executive_skills_01"]


# ---------- the report reads answers the same way the live call does ----------

def test_the_report_path_uses_the_same_readable_answer_layer():
    answers = {
        "sales_executive_introduction_01": "[inaudible]",
        "sales_executive_experience_01": "mujhe aath saal ka experience hai",
        "sales_executive_notice_period_01": "do mahine",
    }
    report = generate_report_from_answers("priya_nair.docx", "sales_executive", answers)
    by_id = {a["question_id"]: a for a in report["key_answers"]}
    assert report["highlights"]["experience"]["stated_years"] == 8
    assert report["highlights"]["availability"]["value"] == "60 days"
    # a transcript that is only noise is not a vague answer
    assert by_id["sales_executive_introduction_01"]["status"] == "no_answer"


def test_safe_process_transcript_returns_an_ordinary_record_with_the_original_text():
    record, check = safe_process_transcript(
        transcript_id="t", candidate_id="c", job_id="j", question_id="q",
        raw_text="I have [noise] about seven years", expected_answer_type="number",
    )
    assert check["status"] == "ok"
    assert record["parsed_value"] == 7
    assert record["raw_text"] == "I have [noise] about seven years"
    assert record["edge_case"] is None


@pytest.mark.parametrize("raw,confidence,code", [
    ("[inaudible]", None, "unintelligible"),
    ("seven years", 0.2, "low_confidence"),
    (12345, None, "bad_input"),
])
def test_an_unreadable_answer_becomes_a_silence_record_with_the_reason(raw, confidence, code):
    record, check = safe_process_transcript(
        transcript_id="t", candidate_id="c", job_id="j", question_id="q",
        raw_text=raw, expected_answer_type="number", confidence_level=confidence,
    )
    assert check["status"] == code
    assert record["edge_case"] == code
    assert record["silence_detected"] is True
    assert record["parsed_value"] is None


def test_the_demo_clock_is_fixed():
    assert DEMO_NOW == datetime(2026, 12, 2, 11, 0)