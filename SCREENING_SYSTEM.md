# AI Screening System: Technical Documentation (Day 32)

This is the one page to read before touching the screening code. It says what
the system does, how an answer travels through it, what each file is for, how
to run it, and what it cannot do yet.

PRD anchors: Phase 3 and 29 (the screening call, retries, call status),
Phase 4 (languages, polite tone), Phase 5 (questions, speech-to-text, answer
analysis, AI screening report), Phase 20 (the decision engine decides, this
system only reports), Phase 64 (clear up doubts without leading the candidate).

**The honest summary:** everything that works on *text* is built and tested
(568 tests). Everything that needs *audio* (placing a call, speech-to-text,
text-to-speech) is not built. The system has only been run on hand-written
answers, never on a real call. See section 8.

---

## 1. What the system does

A candidate who passes resume screening gets an AI call. The system:

1. Picks the questions for that job (10 questions, 7 of them mandatory).
2. After each answer, checks the answer can be read at all.
3. Understands the answer: what was said, what kind of answer it was.
4. Decides what the AI says next (accept, follow up, ask again, move on, end).
5. Scores the answers and looks for hesitation and contradictions.
6. Writes a screening report (JSON and Markdown) for the recruiter.
7. If the call fails, plans a retry and keeps what was already captured.

It never decides hire or reject. That belongs to the decision engine
(PRD Phase 20). The report only gives a score, strengths, risks and missing data.

---

## 2. How an answer travels

```
questions        data/screening_questions/<job>_questions.json     (Day 21-23)
   |
speech-to-text text (+ optional confidence)         <- not built; hand-written today
   |
check_answer()                 can it be read?                      (Day 31)
   |  no  -> ordinary answer, intent "no_answer", edge_case = reason
   |  yes -> noise markers removed, Hindi number phrases converted
   v
process_transcript()           clean text, parsed value             (Day 24)
build_semantic_answer()        intent + value + needs_follow_up     (Day 25)
   |
decide_next_action()           accept / follow_up / recover /       (Day 31)
                               skip_not_captured / end_call
   |
 ... all answers collected ...
   |
score_screening_session()      clarity, relevance, completeness,    (Day 26)
                               consistency -> screening score
build_behavioral_report()      hesitation, uncertainty,             (Day 27)
                               contradictions
build_screening_report()       one report: JSON + Markdown          (Day 28)
   |
plan_call_retry() / questions_for_retry()   if the call did not finish (Day 31)
```

Two rules hold everywhere:

- **`raw_text` is never changed.** Cleaning only produces `normalized_text`.
  What the candidate said can always be audited.
- **No guessing.** If something cannot be read or worked out, the field is
  `None` or says "not captured (reason)". Nothing is filled in to look complete.

---

## 3. Module map

All files are in `screening_ai/` unless stated.

| Day | File | Lines | What it does |
|---|---|---|---|
| 1 | `call_handler.py` | 17 | Original stub. `trigger_call` returns `queued` and the questions. **Not a real call.** |
| 21-23 | `question_categories.py` | 21 | The seven call categories, in asking order |
| | `question_templates.py` | 109 | Role-neutral question text with placeholders |
| | `question_builder.py` | 40 | Fills templates from a parsed job description |
| | `question_bank_generator.py` | 30 | Writes the question banks to `data/screening_questions/` |
| 24 | `transcript_processor.py` | 125 | Builds the transcript record (ids, timestamp, confidence, silence flag) |
| | `transcript_normalizer.py` | 404 | Cleans text per answer type: number, yes/no, currency, duration, list, free text |
| | `cleanup_test_cases.py` | 123 | Sample inputs for the cleanup test report |
| 25 | `answer_understanding.py` | 317 | Intent (answered, vague, off-topic, no answer, partial, declined, clarification request) and the semantic answer |
| 26 | `screening_scoring.py` | 351 | Per-answer and overall screening score |
| 27 | `behavioral_signals.py` | 336 | Hesitation, uncertainty, sentiment, contradictions |
| 28 | `screening_report.py` | 595 | The recruiter report; reads resume data and the ATS score |
| | `sample_report_cases.py` | 94 | Three worked example reports |
| 30 | `evaluation.py` | 170 | Compares the system with human labels |
| 31 | `edge_cases.py` | 407 | Readability check, noise, Hindi numbers, crash-proof wrappers |
| | `call_flow.py` | 428 | Next-step decisions, limits, retry plan |
| 32 | `screening_demo.py` (repo root) | 301 | Three simulated calls end to end |

Data it reads: `data/screening_questions/` (8 jobs x 10 questions),
`data/parsed_jds/` (required skills), `data/skills/` and `data/experience/`
(resume cross-check), `data/candidate_scores/` (ATS score).
Data it writes: `data/screening_reports/` (only when `export_report` is called).

---

## 4. The main functions

| Function | Takes | Gives back |
|---|---|---|
| `load_question_bank(job_id)` | job id such as `sales_executive` | `{"jd_file", "role_title", "questions": [...]}` |
| `safe_build_answer(...)` | one transcript line plus question details | `(answer, check)`. Never raises |
| `safe_process_transcript(...)` | same | `(record, check)`. Used by the report path too |
| `new_call_state(questions)` | the questions for this call | a plain dict (JSON-friendly) tracking attempts and captured answers |
| `decide_next_action(state, question, answer, context)` | state, the question, the answer | `{"action", "step", "say", "then", "question_text"}` |
| `plan_call_retry(reason, attempts_so_far, now)` | how the call ended | `{"call_status", "retry", "retry_at", "reason"}` |
| `questions_for_retry(state, questions)` | state after a call | only the questions still to ask |
| `generate_report_from_answers(candidate_id, job_id, answers)` | `{question_id: raw_text}` | the full report dict |
| `export_report(report)` | a report | writes JSON and Markdown, returns the paths |

Answer shape (a real one, for "do mahine" on a notice-period question):

```json
{
  "question_id": "sales_executive_notice_period_01",
  "category": "notice_period",
  "expected_answer_type": "duration",
  "intent": "answered",
  "value": 60,
  "normalized_text": "60 days",
  "raw_text": "do mahine",
  "needs_follow_up": false,
  "edge_case": null,
  "language_mixed": false
}
```

Report top-level keys: `report_version`, `candidate_id`, `job_id`, `job_title`,
`scores`, `answer_summary`, `highlights`, `key_answers`, `strengths`, `risks`,
`missing_data`, `contradictions`.

---

## 5. Question banks

8 jobs, 10 questions each, 7 mandatory per job. Each question has an `id`
(for example `sales_executive_skills_01`), `category`, `text`,
`expected_answer_type`, `mandatory`, `scoring_importance` and `language`
(all `en`). The categories, in order: introduction, education, experience,
skills, location, salary, notice period.

---

## 6. How to run it

From the project root, with the venv active:

```
python -m pytest -q                      # 568 tests, a few seconds
python screening_demo.py                 # three simulated calls, end to end
python -m screening_ai.evaluation        # the Day 30 answer-checking test
python -m screening_ai.sample_report_cases   # the three Day 28 sample reports
```

On Windows PowerShell do not use `>` to save output. It writes UTF-16 and
breaks the file. Use `| Out-File -Encoding utf8 name.txt` if you must.

Using it from code:

```python
from screening_ai.screening_report import load_question_bank, generate_report_from_answers

report = generate_report_from_answers(
    "priya_nair.docx", "sales_executive",
    {"sales_executive_notice_period_01": "do mahine"},
)
print(report["scores"])
```

A harmless `PermissionError` about rotating `logs/zecpath_ai.log` can appear
on Windows when OneDrive holds the file. It does not affect results.

---

## 6a. Tests

568 tests in total.

| Area | Tests |
|---|---|
| Transcript normalizer / processor | 51 / 17 |
| Answer understanding | 24 |
| Screening scoring | 32 |
| Behavioral signals | 29 |
| Screening report | 33 |
| Screening evaluation (Day 30) | 72 |
| Edge cases / call flow | 46 / 54 |
| Screening demo | 14 |
| Question bank | 16 |
| Resume side (parsing, skills, experience, education, ATS, ranking, fairness, JD) | the rest |

---

## 7. Design choices worth knowing

- **Rules, not a model.** Every decision is a readable rule, so a recruiter or
  developer can see why an answer scored as it did. The cost: it only knows
  the phrasings the rules cover.
- **One bad line is not one bad answer.** A line that cannot be read is
  retried (ask again, easier question) before the question is given up on.
- **A declined answer (such as salary) is respected.** It scores as accepted,
  is not pushed, and is not asked again on a retry.
- **The report and the live call read answers the same way.** Found during the
  Day 32 demo: the report used to skip the readable-answer check, so it could
  disagree with the call. Both now use `safe_process_transcript`.
- **All limits are in one place** (`DEFAULT_LIMITS` in `call_flow.py`) and are
  starting values from the PRD and Day 29 design, not tuned values.

---

## 8. What is not built, and what is not true yet

- **No telephony, speech-to-text or text-to-speech.** Nothing places a call,
  hears, or speaks. `call_handler.py` is still the Day 1 stub.
- **No real confidence scores.** The 0.5 cut-off is a guess until a real
  speech-to-text service is chosen.
- **Never run on a real call.** Evaluation used hand-written answers (119 in
  Day 30, plus the demo calls). Accuracy on real speech is unknown.
- **English call only.** Hindi is read only for "number + unit" phrases
  ("paanch saal"). Malayalam and Tamil are detected, not understood
  (PRD Phase 4 wants all four).
- **A bad line that never clears is reported as "no answer given".** The reason
  is stored on the answer, but the report cannot say "bad line" yet.
- **No API, no database, no web framework.** See `API_DESIGN.md` for the design.
- **No call loop.** `decide_next_action` decides one step. Waiting 5 seconds of
  silence, speaking the line and listening again is not written.
- **Retry timing is a plain hour check.** It ignores weekends, holidays and time zones.
- **Not wired to the recruiter dashboard** (PRD Phase 9) or the decision engine (Phase 20).

Honest verdict and the list of what to do next: `HANDOVER.md` and
`SCREENING_AI_EVALUATION_REPORT.md`.

---

## 9. Other documents

| File | What it covers |
|---|---|
| `API_DESIGN.md` | Proposed API (design only) |
| `HANDOVER.md` | Handover and backlog |
| `SCREENING_AI_EVALUATION_REPORT.md` | Evaluation and production-readiness |
| `SCREENING_DEMO_OUTPUT.md` | Captured output of `python screening_demo.py` |
| `SCREENING_SYSTEM_TEST_REPORT.md` | Day 30 test detail |
| `EDGE_CASE_HANDLING.md` | Day 31 edge cases and retry rules |
| `CONVERSATION_FLOW_DESIGN.md` | Day 29 conversation design |
| `TRANSCRIPT_DATA_ARCHITECTURE.md` | Transcript schema |
| `TRANSCRIPT_CLEANUP_TEST_REPORT.md` | Day 24 cleanup report |