import json

import pytest

from screening_ai.sample_report_cases import SAMPLE_CASES, generate_sample_reports
from screening_ai.screening_report import (
    _format_availability,
    _format_salary,
    export_report,
    generate_report_from_answers,
    load_ats_score,
    load_question_bank,
    load_required_skills,
    render_markdown,
)

KARTHIK, PRIYA, DIVYA = SAMPLE_CASES


def _report_for(case):
    return generate_report_from_answers(case["candidate_id"], case["job_id"], case["answers"])


# ---------- loading real repo data ----------

def test_load_question_bank_returns_the_real_questions():
    bank = load_question_bank("financial_analyst")
    assert len(bank["questions"]) == 10
    assert bank["role_title"] == "Financial Analyst"


def test_load_required_skills_reads_the_parsed_jd():
    assert load_required_skills("financial_analyst") == ["Excel", "Power BI", "SAP FICO"]


def test_load_required_skills_empty_for_unknown_job():
    assert load_required_skills("not_a_real_job") == []


def test_load_ats_score_finds_the_real_score():
    assert load_ats_score("karthik_subramaniam.docx", "financial_analyst") == 0.4086


def test_load_ats_score_none_for_unknown_candidate_or_job():
    assert load_ats_score("nobody_real.docx", "financial_analyst") is None
    assert load_ats_score("karthik_subramaniam.docx", "not_a_real_job") is None


# ---------- formatting ----------

def test_format_salary():
    assert _format_salary({"amount": 1500000, "currency": "INR"}) == "INR 1,500,000"
    assert _format_salary(None) is None


def test_format_availability():
    assert _format_availability(0) == "Immediate"
    assert _format_availability(1) == "1 day"
    assert _format_availability(30) == "30 days"
    assert _format_availability(None) is None


# ---------- report structure ----------

def test_report_has_every_section_the_brief_asks_for():
    report = _report_for(KARTHIK)
    for key in ("scores", "highlights", "key_answers", "strengths", "risks", "missing_data", "contradictions"):
        assert key in report
    for key in ("salary_expectation", "availability", "skills"):
        assert key in report["highlights"]


def test_key_answers_cover_every_question_in_order():
    report = _report_for(KARTHIK)
    bank = load_question_bank("financial_analyst")
    assert [a["question_id"] for a in report["key_answers"]] == [q["id"] for q in bank["questions"]]


def test_experience_answer_is_shown_with_its_unit():
    report = _report_for(KARTHIK)
    experience = next(a for a in report["key_answers"] if a["question_id"].endswith("experience_01"))
    assert experience["answer"] == "7 years"


# ---------- sample 1: clean call, one gap ----------

def test_clean_call_highlights_are_filled_in():
    report = _report_for(KARTHIK)
    highlights = report["highlights"]
    assert highlights["salary_expectation"]["value"] == "INR 1,500,000"
    # "thirty days" said aloud -- needs the Day 24 spoken-days fix to parse
    assert highlights["availability"]["value"] == "30 days"
    assert highlights["location_confirmed"]["value"] == "Yes"
    assert highlights["experience"]["matches_resume"] is True


def test_clean_call_skill_confirmations():
    skills = _report_for(KARTHIK)["highlights"]["skills"]
    assert skills["confirmed_by_resume"] == ["Excel", "Power BI"]
    assert skills["not_on_resume"] == []
    assert skills["required_not_claimed"] == ["SAP FICO"]


def test_clean_call_has_one_risk_and_no_missing_data():
    report = _report_for(KARTHIK)
    assert report["risks"] == ["Required by the job but not confirmed on the call: SAP FICO."]
    assert report["missing_data"] == []
    assert report["contradictions"] == []


def test_clean_call_scores_come_from_real_data():
    report = _report_for(KARTHIK)
    assert report["scores"]["ats_score"] == 0.4086
    assert report["scores"]["screening_score"] > 0.99
    assert report["scores"]["communication_strength"] == "strong"
    assert report["answer_summary"]["answered"] == 10


# ---------- sample 2: mixed call ----------

def test_mixed_call_contradictions_reach_the_report():
    report = _report_for(PRIYA)
    assert len(report["contradictions"]) == 2
    assert any("Years of experience don't agree" in risk for risk in report["risks"])
    assert report["scores"]["communication_strength"] == "needs_follow_up"


def test_mixed_call_experience_differs_from_resume():
    report = _report_for(PRIYA)
    assert report["highlights"]["experience"]["matches_resume"] is False
    assert any("differs from the resume" in risk for risk in report["risks"])


def test_mixed_call_skill_not_on_resume_is_a_risk():
    report = _report_for(PRIYA)
    assert report["highlights"]["skills"]["not_on_resume"] == ["Salesforce"]
    assert any("not on the resume: Salesforce" in risk for risk in report["risks"])


def test_mixed_call_vague_salary_is_not_captured():
    report = _report_for(PRIYA)
    salary = report["highlights"]["salary_expectation"]
    assert salary["status"] == "not_captured"
    assert salary["reason"] == "answer was too vague to use"
    assert any(line.startswith("Expected salary: not captured") for line in report["missing_data"])


def test_mixed_call_hesitation_is_flagged():
    report = _report_for(PRIYA)
    assert any("Frequent filler words" in risk for risk in report["risks"])


def test_high_score_is_not_called_a_strength_when_candidate_contradicted_themselves():
    report = _report_for(PRIYA)
    assert report["scores"]["screening_score"] >= 0.8
    assert not any("Strong overall screening score" in s for s in report["strengths"])


# ---------- sample 3: thin call ----------

def test_thin_call_silence_shows_up_as_missing_data():
    report = _report_for(DIVYA)
    assert report["highlights"]["availability"]["status"] == "not_captured"
    assert report["highlights"]["availability"]["reason"] == "no answer given"
    assert any("Availability (notice period): not captured" in line for line in report["missing_data"])
    assert any("certifications" in line for line in report["missing_data"])


def test_thin_call_skills_not_on_resume():
    skills = _report_for(DIVYA)["highlights"]["skills"]
    assert skills["claimed_on_call"] == ["Google Ads", "SEO"]
    assert skills["confirmed_by_resume"] == []
    assert skills["not_on_resume"] == ["Google Ads", "SEO"]


# ---------- honest gaps in the data itself ----------

def test_unknown_candidate_reports_what_could_not_be_checked():
    report = generate_report_from_answers("nobody_real.docx", "financial_analyst", KARTHIK["answers"])
    assert report["scores"]["ats_score"] is None
    assert report["highlights"]["skills"]["resume_check_available"] is False
    assert report["highlights"]["experience"]["matches_resume"] is None
    joined = " ".join(report["missing_data"])
    assert "No parsed resume skills" in joined
    assert "No parsed resume experience" in joined
    assert "No ATS score" in joined
    # nothing is claimed about resume matches it can't know
    assert not any("matches the resume" in s for s in report["strengths"])
    assert not any("on the resume" in r for r in report["risks"])


def test_a_call_with_no_answers_at_all():
    report = generate_report_from_answers("karthik_subramaniam.docx", "financial_analyst", {})
    assert report["answer_summary"]["answered"] == 0
    assert report["answer_summary"]["by_status"] == {"no_answer": 10}
    assert report["scores"]["screening_score"] == 0.0
    assert any("Low overall screening score" in risk for risk in report["risks"])
    # required skills aren't called "not confirmed" when the question was never answered
    assert report["highlights"]["skills"]["required_not_claimed"] == []
    assert report["highlights"]["skills"]["reason"] == "no answer given"
    assert report["strengths"] == []


# ---------- recruiter-readable version ----------

def test_markdown_has_all_sections_and_the_highlights():
    markdown = render_markdown(_report_for(KARTHIK))
    for heading in ("# Screening Report - Financial Analyst", "## Recruiter highlights",
                    "## Key answers", "## Strengths", "## Risks", "## Missing data"):
        assert heading in markdown
    assert "INR 1,500,000" in markdown
    assert "30 days" in markdown
    assert "Required by job, not confirmed: SAP FICO" in markdown


def test_markdown_says_none_found_for_an_empty_section():
    markdown = render_markdown(_report_for(KARTHIK))
    assert "## Missing data\n\n- None found." in markdown


def test_markdown_says_what_the_screening_score_does_not_include():
    markdown = render_markdown(_report_for(PRIYA))
    assert "Contradictions and hesitation are listed separately under Risks." in markdown


def test_markdown_shows_not_captured_fields_with_a_reason():
    markdown = render_markdown(_report_for(DIVYA))
    assert "**Availability:** not captured (no answer given)" in markdown


# ---------- export ----------

def test_export_writes_json_and_markdown_side_by_side(tmp_path):
    report = _report_for(KARTHIK)
    json_path, md_path = export_report(report, output_dir=tmp_path)
    assert json_path.name == "karthik_subramaniam_docx_financial_analyst_screening_report.json"
    assert md_path.name == "karthik_subramaniam_docx_financial_analyst_screening_report.md"
    assert json.loads(json_path.read_text(encoding="utf-8")) == report
    assert md_path.read_text(encoding="utf-8") == render_markdown(report)


def test_generate_sample_reports_writes_all_three_cases(tmp_path):
    written = generate_sample_reports(output_dir=tmp_path)
    assert len(written) == 3
    assert len(list(tmp_path.glob("*.json"))) == 3
    assert len(list(tmp_path.glob("*.md"))) == 3


@pytest.mark.parametrize("case", SAMPLE_CASES)
def test_every_sample_case_answers_only_real_questions(case):
    bank = load_question_bank(case["job_id"])
    real_ids = {q["id"] for q in bank["questions"]}
    assert set(case["answers"]).issubset(real_ids)