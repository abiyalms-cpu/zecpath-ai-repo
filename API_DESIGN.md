# AI Screening API: Design (Day 32)

**This is a design, not working code.** The repo has no web framework and no
API. `requirements.txt` has no Flask, FastAPI or similar. This note says how
the screening system should be exposed so the portal backend (PRD suggests
Node.js or Python, PostgreSQL or MongoDB) can call it, and it shows which
existing function sits behind each endpoint. In the samples, the `answer`,
`check`, `decision`, plan and report objects are real output from the current
code. The wrapper fields around them (`call_id`, `questions_still_to_ask`
and so on) are proposed.

PRD anchors: Phase 3 and 29 (trigger, retry after 1 hour, configurable maximum,
status Answered / Missed / Failed, office-time window), Phase 5 (questions,
answer analysis, AI screening report, response storage), Phase 9 (the
recruiter dashboard shows ATS score, AI call results, call status).

---

## 1. The idea in one paragraph

The screening code is a set of plain functions that take text and return
dictionaries. It does not place calls or hear audio. So the API has two sides.
The **telephony service** (not built, PRD Phase 4: Twilio, AWS Connect or
similar) talks to the candidate and sends the API what was said as text. The
**portal backend** (not built) asks the API for questions and reports. The
API's job is to keep the state of a call between answers and answer the
question "what should the AI do next?".

```
Candidate <-> telephony + speech-to-text  --(text)-->  Screening API  <--  portal backend / recruiter dashboard
                                          <--(next step)--
```

---

## 2. Endpoints

All bodies are JSON. Ids are the ones already used everywhere in the repo:
`candidate_id` is the resume file name (`priya_nair.docx`), `job_id` is the job
file stem (`sales_executive`), `question_id` is the question's own id.

| # | Method and path | Purpose | Function behind it |
|---|---|---|---|
| 1 | `GET /jobs/{job_id}/questions` | The questions for a job | `load_question_bank` |
| 2 | `POST /calls` | Start a call record for a shortlisted candidate | `new_call_state` |
| 3 | `POST /calls/{call_id}/answers` | Send what the candidate said, get the next step | `safe_build_answer`, then `decide_next_action` |
| 4 | `POST /calls/{call_id}/end` | The call ended (finished, dropped, bad time) | `plan_call_retry`, `questions_for_retry` |
| 5 | `GET /calls/{call_id}` | Status and state of a call | stored state |
| 6 | `POST /calls/{call_id}/report` | Build the screening report | `generate_report_from_answers` |
| 7 | `GET /calls/{call_id}/report` | Read a built report (JSON, or Markdown with `?format=md`) | `render_markdown` |

Out of scope on purpose: deciding hire or reject (PRD Phase 20), and any
interview scheduling (Phase 6).

### 2.1 `GET /jobs/{job_id}/questions`

Response `200`:

```json
{
  "jd_file": "sales_executive",
  "role_title": "Sales Executive",
  "questions": [
    {
      "id": "sales_executive_experience_01",
      "category": "experience",
      "text": "You're applying for the Sales Executive position, could you walk me through your total years of relevant experience?",
      "expected_answer_type": "number",
      "mandatory": true,
      "scoring_importance": 0.2,
      "language": "en"
    }
  ]
}
```

(Shortened to one question. A job has 10.) Unknown job: `404`.

### 2.2 `POST /calls`

```json
{ "candidate_id": "priya_nair.docx", "job_id": "sales_executive", "attempt": 1 }
```

Response `201`: a `call_id`, the first question, and the call state (the
call status is set later, when the call connects or is missed):

```json
{
  "call_id": "c_0001",
  "attempt": 1,
  "next_question_id": "sales_executive_introduction_01",
  "state": { "limits": { "attempts_mandatory": 3, "retry_delay_minutes": 60, "max_call_attempts": 3, "call_window": [10, 18] }, "captured": {}, "not_captured": {}, "prompts": 0, "ended": null }
}
```

`state` is a plain JSON dict by design, so it can be stored in one database
column or document. Only shortlisted candidates may be called (PRD Phase 3).
The API should refuse a call outside the office window, and `409` if the
maximum attempts are already used.

### 2.3 `POST /calls/{call_id}/answers`

Request (what the speech-to-text service returned):

```json
{
  "question_id": "sales_executive_notice_period_01",
  "raw_text": "do mahine",
  "confidence": 0.82
}
```

`raw_text` may be `null` for silence. `confidence` may be omitted.

Response `200`. `answer` is the real output for this input:

```json
{
  "answer": {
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
  },
  "check": { "status": "ok", "detail": null, "noise_markers": 0, "language": "en", "language_mixed": false },
  "decision": { "action": "accept", "step": null, "say": null, "then": "next_question", "question_text": null }
}
```

`decision.action` is one of `accept`, `follow_up`, `recover`,
`skip_not_captured`, `end_call`. When there is something to say, `say` holds
the line for the text-to-speech service, and `question_text` the easier
wording of the question. When `action` is `end_call`, `end_reason` says why.
`then` says whether to stay on the question or go on. The API never returns
an error for an unreadable answer: a bad line comes back as a normal `200`
with `check.status` such as `unintelligible` and a `recover` decision.

### 2.4 `POST /calls/{call_id}/end`

```json
{ "reason": "line_trouble" }
```

Response `200`, real output of `plan_call_retry("line_trouble", 1, ...)`:

```json
{
  "call_status": "Failed",
  "retry": true,
  "retry_at": "2026-12-02T12:00",
  "reason": "retry in 60 minutes, inside the call window",
  "questions_still_to_ask": ["digital_marketing_education_02", "digital_marketing_experience_01"]
}
```

(The question list is shortened here.) `call_status` uses the PRD wording:
`Answered`, `Missed`, `Failed`. A retry call is created with `POST /calls`
and `attempt: 2`, and is given only `questions_still_to_ask`. Answers already
captured and answers the candidate declined are kept, not asked again.

### 2.5 `GET /calls/{call_id}`

```json
{ "call_id": "c_0001", "candidate_id": "priya_nair.docx", "job_id": "sales_executive",
  "attempt": 1, "call_status": "Answered", "captured": 8, "not_captured": 2, "state": { } }
```

### 2.6 and 2.7 Reports

`POST /calls/{call_id}/report` builds the report from the answers stored for
the call (and for earlier attempts of the same candidate and job). It returns
the report with these top-level keys:

`report_version`, `candidate_id`, `job_id`, `job_title`, `scores`,
`answer_summary`, `highlights`, `key_answers`, `strengths`, `risks`,
`missing_data`, `contradictions`.

`scores` looks like this:

```json
{ "screening_score": 0.0952, "ats_score": 0.369, "communication_strength": "strong" }
```

(That sample is a report built from a single answer. A full call gives an
accurate score, for example the demo's Priya call: 87/100.) `ats_score` is
`null` when no ATS score is on file; it is never made up.

---

## 3. Status values

| Value | Meaning | Where it comes from |
|---|---|---|
| `Answered` | Call connected and ran | PRD Phase 29 |
| `Missed` | Candidate did not pick up, retry | PRD Phase 29 |
| `Failed` | Call connected but could not continue (bad line, dropped) | PRD Phase 29 |

The PRD dashboard (Phase 9) also lists `Retried`. That is a count of attempts,
so it is kept as the `attempt` number rather than a fourth status.

---

## 4. Errors

| Code | When |
|---|---|
| `400` | Missing `question_id`, or a question that is not in this job's bank |
| `404` | Unknown job, call or report |
| `409` | Call already ended, or maximum attempts already used |
| `422` | Candidate has no shortlist record for this job |

A garbled, silent or non-English answer is **not** an error. See 2.3.

---

## 5. What the API has to add (not in the code today)

1. **Storing the call.** The code keeps state in a dict. The API must save
   `state` after every answer and each answer record (PRD Phase 5 "candidate
   response storage"). The tables already designed in
   `TRANSCRIPT_DATA_ARCHITECTURE.md` (`screening_sessions`,
   `screening_transcripts`) fit this.
2. **Turning the decision into speech.** `say` is text. A text-to-speech
   service speaks it, in the voice and language the recruiter picked
   (PRD Phase 4).
3. **Silence timing.** The 5-second silence limit is a number in the config.
   The telephony side must measure it and send `raw_text: null`.
4. **Retry scheduling.** `plan_call_retry` computes the time. A scheduler must
   actually place the call then.
5. **Authentication and tenants.** Each company must only see its own
   candidates (PRD non-functional: multi-tenant). Nothing here handles that.
6. **Consent and recording rules** (PRD Phase 10 and 25: consent, call
   recording compliance, audit logs). Not built. A call must not start
   without consent being recorded.
7. **Concurrency.** Two answers for one call arriving together need a lock or
   a version number on the stored state.

---

## 6. Risks and open questions

- The speech-to-text service's real output (does it give a confidence, noise
  markers, a language tag?) decides how well section 2.3 works. The 0.5
  confidence cut-off is a guess until then.
- Only English is understood. The PRD wants Hindi, Malayalam and Tamil, so
  the question bank and the spoken lines would need translating, and the
  answer reading would need work in each language.
- A `/report` for a call with unreadable answers says "no answer given", not
  "bad line" (a known limit, `EDGE_CASE_HANDLING.md`).
- No API has been load tested, and no real call has gone through the logic.