"""
Zecpath AI -- Day 32 screening demo.

Three simulated screening calls, run end to end through the real Day 21-31
code: the question bank, the readable-answer check (edge_cases), the next-step
decision (call_flow), the retry plan, and the Day 24-28 report.

What is real and what is not:
- Real: every module the calls pass through, the question banks, the job
  descriptions, the resume data and the ATS scores.
- Written by hand: what the candidates say. There is still no telephony and no
  speech-to-text in this repo, so a "call" here is a script of what a speech-to-
  text service would have returned. Nothing is spoken or heard.

The three calls:
1. A clean call.
2. A messy call: a noisy line, a confused candidate, Hindi mixed into English,
   a city given instead of yes/no, a declined salary, and a silence.
3. A call that fails (a very bad line ends it early), then the retry call,
   which only asks what is still missing.

Run from the project root:  python screening_demo.py
The output is the same every time (the demo uses a fixed clock).
"""

import logging
from datetime import datetime

from screening_ai.call_flow import (
    decide_next_action, new_call_state, plan_call_retry, questions_for_retry,
)
from screening_ai.edge_cases import safe_build_answer
from screening_ai.screening_report import (
    generate_report_from_answers, load_question_bank, load_required_skills,
)

# The demo clock: a fixed time, so the retry plan prints the same every run.
DEMO_NOW = datetime(2026, 12, 2, 11, 0)

# Each question maps to the list of things the candidate says, in order. A
# plain string is what speech-to-text returned. None is silence. A
# (text, confidence) pair carries the speech-to-text confidence score. If the
# list runs out, the candidate repeats their last line.
CLEAN_CALL = {
    "title": "Call 1 - a clean call",
    "candidate_id": "karthik_subramaniam.docx",
    "job_id": "financial_analyst",
    "script": {
        "financial_analyst_introduction_01":
            ["I'm a financial analyst with about seven years of experience, mostly in forecasting and budgeting"],
        "financial_analyst_education_01": ["I did my MBA in Finance from Delhi University"],
        "financial_analyst_education_02": ["Yes, I completed my FRM Level 1 certification two years ago"],
        "financial_analyst_experience_01": ["seven years"],
        "financial_analyst_experience_02":
            ["Yes, I worked as a financial analyst for seven years at a consulting firm"],
        "financial_analyst_skills_01": ["I've worked with Excel and Power BI", "no, not yet"],
        "financial_analyst_skills_02":
            ["I haven't used SAP FICO yet but I'd pick it up quickly, I've worked with other ERP tools"],
        "financial_analyst_location_01": ["yes I'm based in Mumbai"],
        "financial_analyst_salary_01": ["around 15 lakhs per annum"],
        "financial_analyst_notice_period_01": ["thirty days"],
    },
}

MESSY_CALL = {
    "title": "Call 2 - a messy call",
    "candidate_id": "priya_nair.docx",
    "job_id": "sales_executive",
    "script": {
        "sales_executive_introduction_01": [
            "[inaudible]",
            "um, so I've been in sales for, like, around six years, mostly B2B, handling client accounts",
        ],
        "sales_executive_education_01": ["um, I have a BBA in, uh, marketing"],
        "sales_executive_education_02": [None],
        "sales_executive_experience_01": [
            "what do you mean by total experience?",
            "mujhe aath saal ka experience hai",
        ],
        "sales_executive_experience_02":
            ["yes, so I worked as a sales executive for, um, about six years at an FMCG company"],
        "sales_executive_skills_01": [
            "uh, I have used negotiation and, like, a bit of Salesforce",
            "no, not yet",
        ],
        "sales_executive_skills_02": ["I think maybe I could pick up Zoho, probably quite quickly"],
        "sales_executive_location_01": [
            "I'm in Bangalore right now",
            "no, I would need to relocate",
        ],
        "sales_executive_salary_01": ["I would prefer not to say right now"],
        "sales_executive_notice_period_01": [None, "do mahine"],
    },
}

FAILING_CALL = {
    "title": "Call 3a - a call that fails",
    "candidate_id": "divya_menon.docx",
    "job_id": "digital_marketing",
    "script": {
        "digital_marketing_introduction_01": ["I work in digital marketing, mostly social media campaigns"],
        "digital_marketing_education_01": ["B.Com"],
        "digital_marketing_education_02": [None],
        "digital_marketing_experience_01": [("five years", 0.3)],
        "digital_marketing_experience_02": ["[static]"],
    },
}

RETRY_CALL = {
    "title": "Call 3b - the retry call, one hour later",
    "candidate_id": "divya_menon.docx",
    "job_id": "digital_marketing",
    "script": {
        "digital_marketing_education_02": [None],
        "digital_marketing_experience_01": ["five years"],
        "digital_marketing_experience_02": ["yes, about five years at a digital agency"],
        "digital_marketing_skills_01": ["I've used SEO and Google Ads"],
        "digital_marketing_skills_02": ["I would like to learn Meta Ads and Mailchimp"],
        "digital_marketing_location_01": ["yes I'm in Hyderabad"],
        "digital_marketing_salary_01": ["around 8 lakhs per annum"],
        "digital_marketing_notice_period_01": ["do mahine"],
    },
}


def _quiet_logs():
    """The pipeline logs every step. Keep the demo output readable by showing
    only warnings; the log file still records warnings and errors."""
    for name in list(logging.root.manager.loggerDict):
        if name.startswith(("screening_ai", "utils", "parsers")):
            logging.getLogger(name).setLevel(logging.WARNING)


def _split(utterance):
    """(text, confidence) from a script entry."""
    if isinstance(utterance, tuple):
        return utterance
    return utterance, None


def _show(text, width=78):
    text = " ".join(str(text).split())
    return text if len(text) <= width else text[: width - 3] + "..."


def simulate_call(call, questions, attempt=1, previous_answers=None, verbose=True):
    """Runs one simulated call question by question. Returns a dict with the
    final answers (merged with `previous_answers` from an earlier call), the
    call state, how the call ended, and a log of every turn."""
    job_id = call["job_id"]
    required_skills = load_required_skills(job_id)
    state = new_call_state(questions)
    final_answers = dict(previous_answers or {})
    turns = []
    end_reason = None

    if verbose:
        print()
        print("=" * 78)
        print(f"{call['title']}  ({call['candidate_id']} for {job_id}, attempt {attempt})")
        print("=" * 78)

    for question in questions:
        utterances = call["script"].get(question["id"], [None])
        if verbose:
            print()
            print(f"AI asks [{question['category']}]: {_show(question['text'])}")
        position = 0
        while True:
            said, confidence = _split(utterances[min(position, len(utterances) - 1)])
            position += 1

            answer, check = safe_build_answer(
                transcript_id=f"{call['candidate_id']}_{question['id']}_{position}",
                candidate_id=call["candidate_id"], job_id=job_id, question_id=question["id"],
                raw_text=said, expected_answer_type=question["expected_answer_type"],
                category=question["category"], confidence_level=confidence,
                canonical_skills=required_skills if question["category"] == "skills" else None,
            )

            context = {}
            if question["category"] == "skills" and question["expected_answer_type"] == "list":
                claimed = answer["value"] or []
                context["required_skills_missing"] = [s for s in required_skills if s not in claimed]

            decision = decide_next_action(state, question, answer, context)
            turns.append({"question_id": question["id"], "said": said, "check": check["status"],
                          "intent": answer["intent"], "action": decision["action"], "step": decision["step"]})

            if verbose:
                note = "" if check["status"] in ("ok", "silence") else f"  [line problem: {check['status']}]"
                if check["language_mixed"]:
                    note += "  [mixed language]"
                heard = "(silence)" if said is None else f'"{_show(said, 60)}"'
                print(f"  candidate: {heard}{note}")
                print(f"  system:    {decision['action']}" + (f" / {decision['step']}" if decision["step"] else ""))
                if decision["say"]:
                    print(f"  AI says:   {_show(decision['say'])}")
                if decision.get("question_text"):
                    print(f"  easier Q:  {_show(decision['question_text'])}")

            # Keep the answer the report should use: a usable answer, and a
            # later one only if it actually says something (a "no, not yet" to
            # a skills follow-up must not wipe out the skills already named).
            if answer["intent"] in ("answered", "declined") and not answer["edge_case"]:
                nothing_new = answer["value"] is None or answer["value"] == []
                if question["id"] not in final_answers or not nothing_new:
                    final_answers[question["id"]] = said

            if decision["action"] == "end_call":
                end_reason = decision["end_reason"]
                break
            if decision["action"] in ("accept", "skip_not_captured"):
                break
        if end_reason:
            break

    return {"state": state, "final_answers": final_answers, "turns": turns, "end_reason": end_reason}


def _print_call_result(result, questions):
    state = result["state"]
    print()
    print("-" * 78)
    if result["end_reason"]:
        print(f"Call ended early: {result['end_reason']}")
    else:
        print("Call finished all its questions.")
    print(f"Captured: {len(state['captured'])}   Not captured: {len(state['not_captured'])}")
    for question_id, info in state["not_captured"].items():
        print(f"  not captured - {question_id}: {info['reason']}")
    remaining = questions_for_retry(state, questions)
    if remaining:
        print(f"Still to ask on a retry call: {len(remaining)} question(s)")


def _print_report(report):
    scores = report["scores"]
    ats = scores["ats_score"]
    print()
    print("-" * 78)
    print(f"SCREENING REPORT: {report['candidate_id']} for {report['job_title']}")
    print(f"  Screening score: {scores['screening_score'] * 100:.0f}/100   "
          f"ATS score: {'not on file' if ats is None else f'{ats * 100:.0f}/100'}   "
          f"Communication: {scores['communication_strength']}")
    summary = report["answer_summary"]
    print(f"  Answers: {summary['answered']} of {summary['total_questions']} usable   {summary['by_status']}")
    for heading, key in (("Strengths", "strengths"), ("Risks", "risks"), ("Missing data", "missing_data")):
        items = report[key]
        print(f"  {heading}:" + ("  none found" if not items else ""))
        for item in items:
            print(f"    - {item}")


def run_demo(verbose=True):
    """Runs all the demo calls and returns the three reports, so a test (or a
    caller) can check them."""
    _quiet_logs()
    reports = {}

    for call in (CLEAN_CALL, MESSY_CALL):
        questions = load_question_bank(call["job_id"])["questions"]
        result = simulate_call(call, questions, verbose=verbose)
        if verbose:
            _print_call_result(result, questions)
        report = generate_report_from_answers(call["candidate_id"], call["job_id"], result["final_answers"])
        if verbose:
            _print_report(report)
        reports[call["title"]] = report

    # Call 3: it fails, the retry is planned, the retry call asks only what is missing.
    questions = load_question_bank(FAILING_CALL["job_id"])["questions"]
    first = simulate_call(FAILING_CALL, questions, attempt=1, verbose=verbose)
    if verbose:
        _print_call_result(first, questions)
    plan = plan_call_retry(first["end_reason"] or "completed", attempts_so_far=1, now=DEMO_NOW)
    if verbose:
        print(f"Retry plan: status {plan['call_status']}, retry={plan['retry']}, "
              f"at {plan['retry_at']} ({plan['reason']})")

    remaining = questions_for_retry(first["state"], questions)
    second = simulate_call(RETRY_CALL, remaining, attempt=2,
                           previous_answers=first["final_answers"], verbose=verbose)
    if verbose:
        _print_call_result(second, remaining)
    report = generate_report_from_answers(
        FAILING_CALL["candidate_id"], FAILING_CALL["job_id"], second["final_answers"]
    )
    if verbose:
        _print_report(report)
    reports[RETRY_CALL["title"]] = report

    if verbose:
        print()
        print("=" * 78)
        print("Demo finished. These were simulated calls: no audio was spoken or heard.")
    return reports


if __name__ == "__main__":
    run_demo()