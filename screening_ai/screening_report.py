"""
Day 28 -- AI Screening Report Generator.

Days 24-27 each produced one piece of the picture: cleaned answers, what
each answer meant, how good it was, and how it was said. This module puts
them on one page for a recruiter -- the "AI screening report per candidate"
that PRD Phase 5 names as its output.

Nothing new is analysed here. Every line in a report comes from something
an earlier day already computed (or from data already in the repo: the
question bank, the parsed job description, the resume skills/experience,
the ATS score), and the report only reorders and words it.

Two outputs per candidate, built from the same report dict:
- JSON      -- for the system to store and read back
- Markdown  -- for a recruiter to read (opens anywhere, prints to PDF)

Public entry points:
- build_screening_report()          assemble the report dict from the pieces
- render_markdown()                 recruiter-readable version
- export_report()                   write both files to disk
- generate_report_from_answers()    run the whole Day 24-27 pipeline on a set
                                    of answers, then build the report (used
                                    for the sample reports and the tests)
"""

import json
import re
from pathlib import Path

from screening_ai.edge_cases import safe_process_transcript
from screening_ai.answer_understanding import understand_candidate_answers
from screening_ai.screening_scoring import (
    _EXPERIENCE_CLOSE_YEARS,
    load_resume_cross_check,
    score_screening_session,
)
from screening_ai.behavioral_signals import build_behavioral_report
from utils.logger import get_logger

logger = get_logger(__name__)

REPORT_VERSION = "1.0"

# Thresholds. The hesitation / uncertainty cut-offs are the same ones Day 27
# uses to call an answer set "moderate", so the report never disagrees with
# the behavioral report it was built from.
_STRONG_SCORE = 0.8
_LOW_SCORE = 0.5
_HESITATION_NOTICEABLE = 0.1
_UNCERTAINTY_NOTICEABLE = 0.3

# The five answers the candidate profile (Day 25) pulls a trusted value out
# of, and the plain label a recruiter would use for each.
_PROFILE_FIELDS = {
    ("salary", "currency"): "Expected salary",
    ("notice_period", "duration"): "Availability (notice period)",
    ("location", "yes_no"): "Location",
    ("experience", "number"): "Total experience",
    ("skills", "list"): "Skills",
}

_INTENT_REASON = {
    "no_answer": "no answer given",
    "partial_answer": "answer was cut off",
    "vague": "answer was too vague to use",
    "off_topic": "answer was off-topic",
    "declined": "candidate chose not to answer",
    "clarification_request": "candidate asked for the question to be repeated",
    "answered": "answer given, but it was not a clear yes or no",
}


# ---------- loading real repo data ----------

def load_question_bank(job_id, questions_dir="data/screening_questions"):
    path = Path(questions_dir) / f"{job_id}_questions.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_required_skills(job_id, jd_dir="data/parsed_jds"):
    """Skill names the parsed job description requires. Empty list if the
    JD file isn't there -- the report then simply can't say which required
    skills went unconfirmed, and says nothing rather than guessing."""
    path = Path(jd_dir) / f"{job_id}.json"
    if not path.exists():
        return []
    jd = json.loads(path.read_text(encoding="utf-8"))
    return [s["name"] for s in jd.get("required_skills", [])]


def load_ats_score(candidate_id, job_id, scores_dir="data/candidate_scores"):
    """The candidate's Phase 2 ATS score for this job, or None if there's no
    score on file for that resume/job pair. Looked up by the `resume` field
    inside each file, since the file names are irregular."""
    folder = Path(scores_dir)
    if not folder.exists():
        return None
    for path in folder.glob("*.json"):
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if record.get("resume") != candidate_id:
            continue
        for entry in record.get("scores", []):
            if entry.get("jd_file") == job_id:
                return entry.get("final_score")
    return None


# ---------- small formatting helpers ----------

def _format_salary(value):
    if value is None:
        return None
    if isinstance(value, dict):
        return f"{value.get('currency', 'INR')} {value['amount']:,.0f}"
    return str(value)


def _format_availability(days):
    if days is None:
        return None
    if not isinstance(days, (int, float)):
        return str(days)
    if days == 0:
        return "Immediate"
    return f"{days:g} day" if days == 1 else f"{days:g} days"


def _format_yes_no(value):
    if value is None:
        return None
    return "Yes" if value else "No"


def _short_id(question_id, job_id):
    prefix = f"{job_id}_"
    return question_id[len(prefix):] if question_id.startswith(prefix) else question_id


def _intent_of(answers, category, answer_type):
    """Intent of the answer a profile field comes from, or None if that
    question wasn't part of this session at all."""
    for answer in answers:
        if answer["category"] == category and answer["expected_answer_type"] == answer_type:
            return answer["intent"]
    return None


def _field(display_value, intent):
    if display_value is not None:
        return {"status": "stated", "value": display_value}
    return {
        "status": "not_captured",
        "value": None,
        "reason": _INTENT_REASON.get(intent, "question was not asked"),
    }


# ---------- the report sections ----------

def _build_key_answers(answers, questions_by_id, screening_result, job_id):
    score_by_question = {
        item["question_id"]: item["question_score"] for item in screening_result["breakdown"]
    }
    key_answers = []
    for answer in answers:
        question = questions_by_id.get(answer["question_id"], {})
        shown = answer["normalized_text"] or answer["raw_text"] or None
        if answer["intent"] == "no_answer":
            shown = None
        elif (answer["category"] == "experience" and answer["expected_answer_type"] == "number"
              and isinstance(answer["value"], (int, float))):
            shown = f"{answer['value']:g} years"  # a bare "7" means nothing to a recruiter
        key_answers.append({
            "question_id": answer["question_id"],
            "category": answer["category"],
            "question": question.get("text"),
            "mandatory": bool(question.get("mandatory", False)),
            "answer": shown,
            "status": answer["intent"],
            "score": score_by_question.get(answer["question_id"]),
        })
    return key_answers


def _build_highlights(answers, profile, resume_skills, resume_experience_months, required_skills):
    salary = _field(
        _format_salary(profile["salary_expectation"]),
        _intent_of(answers, "salary", "currency"),
    )
    availability = _field(
        _format_availability(profile["availability_days"]),
        _intent_of(answers, "notice_period", "duration"),
    )
    location = _field(
        _format_yes_no(profile["location_confirmed"]),
        _intent_of(answers, "location", "yes_no"),
    )

    # experience: stated on the call vs what the resume shows
    stated_years = profile["experience_years"]
    resume_years = round(resume_experience_months / 12, 1) if resume_experience_months is not None else None
    if stated_years is None or resume_experience_months is None:
        matches_resume = None
    else:
        matches_resume = abs(stated_years - resume_experience_months / 12) <= _EXPERIENCE_CLOSE_YEARS
    experience = {
        "stated_years": stated_years,
        "resume_years": resume_years,
        "matches_resume": matches_resume,
    }
    if stated_years is None:
        experience["reason"] = _INTENT_REASON.get(
            _intent_of(answers, "experience", "number"), "question was not asked"
        )

    # skills: what was claimed, and whether the resume backs it up
    claimed = list(profile["skills"])
    resume_check_available = resume_skills is not None
    resume_lower = {s.lower() for s in (resume_skills or [])}
    claimed_lower = {s.lower() for s in claimed}
    skills_answered = any(
        a["category"] == "skills" and a["expected_answer_type"] == "list" and a["intent"] == "answered"
        for a in answers
    )
    skills = {
        "claimed_on_call": claimed,
        "resume_check_available": resume_check_available,
        "confirmed_by_resume": [s for s in claimed if s.lower() in resume_lower] if resume_check_available else [],
        "not_on_resume": [s for s in claimed if s.lower() not in resume_lower] if resume_check_available else [],
        # only meaningful if the candidate actually answered the skills question
        "required_not_claimed": (
            [s for s in required_skills if s.lower() not in claimed_lower] if skills_answered else []
        ),
    }
    if not skills_answered:
        skills["reason"] = _INTENT_REASON.get(
            _intent_of(answers, "skills", "list"), "question was not asked"
        )

    return {
        "salary_expectation": salary,
        "availability": availability,
        "location_confirmed": location,
        "experience": experience,
        "skills": skills,
    }


def _build_strengths(screening_score, answers, questions, highlights, behavior):
    strengths = []

    # A high score isn't a strength to point at if the candidate contradicted
    # themselves on the same call -- the contradiction goes under Risks instead.
    if screening_score >= _STRONG_SCORE and not behavior["contradictions"]:
        strengths.append(f"Strong overall screening score ({screening_score * 100:.0f}/100).")

    mandatory_ids = [q["id"] for q in questions if q.get("mandatory")]
    answered_ids = {a["question_id"] for a in answers if a["intent"] == "answered"}
    if mandatory_ids and all(qid in answered_ids for qid in mandatory_ids):
        strengths.append(f"All {len(mandatory_ids)} mandatory questions were answered clearly.")

    experience = highlights["experience"]
    if experience["matches_resume"]:
        strengths.append(
            f"Stated experience ({experience['stated_years']:g} years) matches the resume "
            f"({experience['resume_years']:g} years)."
        )

    skills = highlights["skills"]
    if skills["confirmed_by_resume"] and not skills["not_on_resume"]:
        strengths.append(
            f"Every skill claimed on the call is on the resume ({', '.join(skills['confirmed_by_resume'])})."
        )

    if (highlights["salary_expectation"]["status"] == "stated"
            and highlights["availability"]["status"] == "stated"):
        strengths.append("Gave both an expected salary and a notice period.")

    avg_hesitation = behavior["average_hesitation_ratio"]
    avg_uncertainty = behavior["average_uncertainty_score"]
    if (avg_hesitation is not None and avg_uncertainty is not None
            and avg_hesitation < _HESITATION_NOTICEABLE and avg_uncertainty < _UNCERTAINTY_NOTICEABLE):
        strengths.append("Answered with little hesitation or hedging.")

    return strengths


def _build_risks(screening_score, answers, highlights, behavior, job_id):
    risks = []

    for item in behavior["contradictions"]:
        risks.append(
            f"Years of experience don't agree: {item['value_a']:g} "
            f"({_short_id(item['question_a'], job_id)}) vs {item['value_b']:g} "
            f"({_short_id(item['question_b'], job_id)})."
        )

    experience = highlights["experience"]
    if experience["matches_resume"] is False:
        risks.append(
            f"Stated experience ({experience['stated_years']:g} years) differs from the resume "
            f"({experience['resume_years']:g} years)."
        )

    skills = highlights["skills"]
    if skills["not_on_resume"]:
        risks.append(
            f"Claimed on the call but not on the resume: {', '.join(skills['not_on_resume'])}."
        )
    if skills["required_not_claimed"]:
        risks.append(
            f"Required by the job but not confirmed on the call: {', '.join(skills['required_not_claimed'])}."
        )

    for answer in answers:
        if answer["intent"] in ("vague", "off_topic"):
            kind = "vague" if answer["intent"] == "vague" else "off-topic"
            risks.append(f"{answer['category'].replace('_', ' ').capitalize()} answer was {kind}.")

    avg_hesitation = behavior["average_hesitation_ratio"]
    if avg_hesitation is not None and avg_hesitation >= _HESITATION_NOTICEABLE:
        risks.append(f"Frequent filler words (about {avg_hesitation * 100:.0f}% of words spoken).")
    avg_uncertainty = behavior["average_uncertainty_score"]
    if avg_uncertainty is not None and avg_uncertainty >= _UNCERTAINTY_NOTICEABLE:
        risks.append("Several answers were hedged or uncertain.")

    if screening_score < _LOW_SCORE:
        risks.append(f"Low overall screening score ({screening_score * 100:.0f}/100).")

    return risks


def _build_missing_data(answers, questions_by_id, highlights, resume_skills, resume_experience_months, ats_score):
    missing = []

    # Profile fields that didn't make it into the trusted profile.
    for answer in answers:
        label = _PROFILE_FIELDS.get((answer["category"], answer["expected_answer_type"]))
        if label and answer["intent"] != "answered":
            line = f"{label}: not captured ({_INTENT_REASON[answer['intent']]})."
            if questions_by_id.get(answer["question_id"], {}).get("mandatory"):
                line = line[:-1] + " - mandatory question."
            missing.append(line)

    # Everything else that was skipped or cut off.
    for answer in answers:
        if (answer["category"], answer["expected_answer_type"]) in _PROFILE_FIELDS:
            continue
        if answer["intent"] in ("no_answer", "partial_answer"):
            text = questions_by_id.get(answer["question_id"], {}).get("text", answer["question_id"])
            verb = "No answer to" if answer["intent"] == "no_answer" else "Answer cut off for"
            missing.append(f'{verb} "{text}"')

    if resume_skills is None:
        missing.append("No parsed resume skills on file, so skill claims could not be checked.")
    if resume_experience_months is None:
        missing.append("No parsed resume experience on file, so stated experience could not be checked.")
    if ats_score is None:
        missing.append("No ATS score on file for this candidate and job.")

    return missing


def build_screening_report(*, candidate_id, job_id, job_title, questions, semantic_answers, profile,
                           screening_result, behavioral_report, resume_skills=None,
                           resume_experience_months=None, required_skills=None, ats_score=None):
    """Assemble one candidate's report from what Days 24-27 already produced.
    `questions` is the question bank's list of question dicts."""
    required_skills = required_skills or []
    questions_by_id = {q["id"]: q for q in questions}
    screening_score = screening_result["final_screening_score"]

    highlights = _build_highlights(
        semantic_answers, profile, resume_skills, resume_experience_months, required_skills
    )

    intent_counts = {}
    for answer in semantic_answers:
        intent_counts[answer["intent"]] = intent_counts.get(answer["intent"], 0) + 1

    return {
        "report_version": REPORT_VERSION,
        "candidate_id": candidate_id,
        "job_id": job_id,
        "job_title": job_title,
        "scores": {
            "screening_score": screening_score,
            "ats_score": ats_score,
            "communication_strength": behavioral_report["communication_strength"],
        },
        "answer_summary": {
            "total_questions": len(semantic_answers),
            "answered": intent_counts.get("answered", 0),
            "by_status": intent_counts,
        },
        "highlights": highlights,
        "key_answers": _build_key_answers(semantic_answers, questions_by_id, screening_result, job_id),
        "strengths": _build_strengths(screening_score, semantic_answers, questions, highlights, behavioral_report),
        "risks": _build_risks(screening_score, semantic_answers, highlights, behavioral_report, job_id),
        "missing_data": _build_missing_data(
            semantic_answers, questions_by_id, highlights,
            resume_skills, resume_experience_months, ats_score,
        ),
        "contradictions": behavioral_report["contradictions"],
    }


# ---------- recruiter-readable version ----------

def _percent(score):
    return "not available" if score is None else f"{score * 100:.0f}/100"


def _bullets(items):
    return [f"- {item}" for item in items] if items else ["- None found."]


def render_markdown(report):
    scores = report["scores"]
    highlights = report["highlights"]
    summary = report["answer_summary"]

    lines = [
        f"# Screening Report - {report['job_title']}",
        "",
        f"Candidate: {report['candidate_id']}  ",
        f"Job: {report['job_id']}",
        "",
        "| Screening score | ATS score | Communication | Questions answered |",
        "|---|---|---|---|",
        f"| {_percent(scores['screening_score'])} | {_percent(scores['ats_score'])} | "
        f"{scores['communication_strength'].replace('_', ' ')} | "
        f"{summary['answered']} of {summary['total_questions']} |",
        "",
        "The screening score reflects answer quality and resume consistency. "
        "Contradictions and hesitation are listed separately under Risks.",
        "",
        "## Recruiter highlights",
        "",
    ]

    for label, key in (("Expected salary", "salary_expectation"),
                       ("Availability", "availability"),
                       ("Location confirmed", "location_confirmed")):
        field = highlights[key]
        if field["status"] == "stated":
            lines.append(f"- **{label}:** {field['value']}")
        else:
            lines.append(f"- **{label}:** not captured ({field['reason']})")

    experience = highlights["experience"]
    if experience["stated_years"] is None:
        lines.append(f"- **Experience:** not captured ({experience['reason']})")
    else:
        text = f"{experience['stated_years']:g} years stated"
        if experience["resume_years"] is not None:
            verdict = "consistent" if experience["matches_resume"] else "does not match"
            text += f", resume shows {experience['resume_years']:g} years ({verdict})"
        else:
            text += ", resume experience not available to check"
        lines.append(f"- **Experience:** {text}")

    skills = highlights["skills"]
    if "reason" in skills:
        lines.append(f"- **Skills:** not captured ({skills['reason']})")
    else:
        claimed = ", ".join(skills["claimed_on_call"]) or "none of the listed skills"
        lines.append(f"- **Skills claimed on the call:** {claimed}")
        if skills["resume_check_available"]:
            if skills["confirmed_by_resume"]:
                lines.append(f"  - Confirmed by resume: {', '.join(skills['confirmed_by_resume'])}")
            if skills["not_on_resume"]:
                lines.append(f"  - Not on resume: {', '.join(skills['not_on_resume'])}")
        if skills["required_not_claimed"]:
            lines.append(f"  - Required by job, not confirmed: {', '.join(skills['required_not_claimed'])}")

    lines += ["", "## Key answers", ""]
    for number, item in enumerate(report["key_answers"], start=1):
        category = item["category"].replace("_", " ").capitalize()
        score_text = "" if item["score"] is None else f", score {item['score']:.2f}"
        lines.append(f"{number}. **{category}** ({item['status'].replace('_', ' ')}{score_text})")
        lines.append(f"   Q: {item['question']}")
        lines.append(f"   A: {item['answer'] if item['answer'] else '(no answer)'}")

    lines += ["", "## Strengths", ""] + _bullets(report["strengths"])
    lines += ["", "## Risks", ""] + _bullets(report["risks"])
    lines += ["", "## Missing data", ""] + _bullets(report["missing_data"])
    lines.append("")
    return "\n".join(lines)


# ---------- export ----------

def _file_stem(candidate_id, job_id):
    return re.sub(r"[^A-Za-z0-9]+", "_", f"{candidate_id}_{job_id}").strip("_") + "_screening_report"


def export_report(report, output_dir="data/screening_reports"):
    """Write the JSON and Markdown versions side by side. Returns both paths.
    Written as UTF-8 explicitly so it behaves the same on Windows."""
    folder = Path(output_dir)
    folder.mkdir(parents=True, exist_ok=True)
    stem = _file_stem(report["candidate_id"], report["job_id"])

    json_path = folder / f"{stem}.json"
    md_path = folder / f"{stem}.md"
    json_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    logger.info("Screening report written for %s / %s", report["candidate_id"], report["job_id"])
    return json_path, md_path


# ---------- full pipeline, Day 24 -> Day 28 ----------

def generate_report_from_answers(candidate_id, job_id, answers_by_question):
    """Run a set of raw answers (question_id -> what the candidate said,
    or None / missing for silence) through the whole Day 24-27 pipeline,
    then build the report. Uses the real question bank, parsed job
    description, resume data and ATS score already in the repo."""
    bank = load_question_bank(job_id)
    questions = bank["questions"]
    required_skills = load_required_skills(job_id)
    canonical_skills = required_skills or None

    records_with_categories = []
    categories_by_question = {}
    importance_by_question = {}
    for question in questions:
        record, _ = safe_process_transcript(
            transcript_id=f"{candidate_id}_{question['id']}",
            candidate_id=candidate_id,
            job_id=job_id,
            question_id=question["id"],
            raw_text=answers_by_question.get(question["id"]),
            expected_answer_type=question["expected_answer_type"],
            canonical_skills=canonical_skills if question["expected_answer_type"] == "list" else None,
        )
        records_with_categories.append((record, question["category"]))
        categories_by_question[question["id"]] = question["category"]
        importance_by_question[question["id"]] = question["scoring_importance"]

    semantic_answers, profile = understand_candidate_answers(
        records_with_categories, canonical_skills=canonical_skills
    )

    cross_check = load_resume_cross_check(candidate_id)
    screening_result = score_screening_session(
        semantic_answers, categories_by_question, importance_by_question,
        resume_skills=cross_check["resume_skills"],
        resume_experience_months=cross_check["resume_experience_months"],
    )
    behavioral_report = build_behavioral_report(semantic_answers)

    return build_screening_report(
        candidate_id=candidate_id,
        job_id=job_id,
        job_title=bank.get("role_title", job_id),
        questions=questions,
        semantic_answers=semantic_answers,
        profile=profile,
        screening_result=screening_result,
        behavioral_report=behavioral_report,
        resume_skills=cross_check["resume_skills"],
        resume_experience_months=cross_check["resume_experience_months"],
        required_skills=required_skills,
        ats_score=load_ats_score(candidate_id, job_id),
    )


# ---------- Honest gaps ----------
#
# - The report makes NO hire / reject recommendation. The brief doesn't ask
#   for one, and the PRD gives that job to the scoring & decision engine
#   (Phase 20) that combines every round. A report that quietly said "hire"
#   would be doing that engine's job with a fraction of its inputs.
# - Strengths and risks are rule-based sentences built only from signals an
#   earlier day already computed. They are not freshly written AI prose, so
#   they can only say what those signals can say.
# - Skill confirmation is a name match against the resume's extracted skill
#   list, exactly like Day 26's consistency check. "CRM" said on the call
#   against "Customer Relationship Management" on the resume reads as
#   "not on resume" -- there is no synonym handling here.
# - Salary, notice period and location have no resume ground truth, so the
#   report shows them as STATED by the candidate, never as verified.
# - Strengths/risks thresholds (80/100 strong, under 50/100 low, hesitation
#   and hedging cut-offs) are reasonable starting points, not calibrated
#   against recruiter outcomes -- there is no hiring-outcome data in this
#   repo to calibrate against.
# - JSON and Markdown only. No PDF: requirements.txt has no PDF-writing
#   library, and adding a dependency for a format the brief doesn't name
#   isn't worth it. The Markdown prints to PDF from any viewer.
# - Built from text transcripts. There is still no real call audio.