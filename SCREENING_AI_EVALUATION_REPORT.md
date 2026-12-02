# AI Screening Evaluation Report (Day 32)

**Question this answers:** how good is the screening system, how do we know,
and is it ready for real candidates?

**Short answer:** the logic works on the cases it was tested on, and the
numbers below are real. But every test used hand-written answers, never a real
call, so **the system is not production-ready.** What is missing is not more
rules. It is real calls to measure against.

---

## 1. What was measured and how

| Check | What it is | Source |
|---|---|---|
| Answer understanding vs human labels | 119 answers a recruiter would label (usable, unclear, declined, off-topic, silence, asked to repeat or explain), compared with what the system decided, plus the value it should have picked up | `python -m screening_ai.evaluation` (Day 30) |
| Unit and behaviour tests | 568 automated tests across the screening, resume and scoring code | `python -m pytest -q` |
| Edge cases | 100 tests for noisy, silent, mixed-language and crashing input, and for the call flow and retry rules | Day 31 |
| End-to-end demo | 3 simulated calls through the whole pipeline to a report | `python screening_demo.py` (Day 32) |

Two labelled sets were used, and the difference matters:

| Set | Answers | Used to tune the system? |
|---|---|---|
| Tuning set | 70 | Yes. Fixes were built against it |
| Held-out set | 49 | No, not until after its first result was recorded |

The labels were written by the developer; the project owner reviewed the
tuning set and changed nothing. **No outside annotator and no real recruiter
labelled the held-out set**, so a second pair of eyes is still missing.

---

## 2. Results

### 2.1 Answer understanding (Day 30)

| | Before the Day 30 fixes | After |
|---|---|---|
| Tuning set, correct | 46 of 70 | 70 of 70 (values 33 of 33) |
| Held-out set, correct, **first run after the fixes** | 32 of 49 (before) -> **39 of 49 (79.6%)** | |
| Held-out set, after the remaining misses were fixed | | 48 of 49 (98.0%), values 24 of 24 |
| Good answers wrongly flagged (false rejection), tuning set | 40.9% | 0 of 44 |
| Good answers wrongly flagged, held-out, first run | 37.9% | 13.8% |
| Bad answers wrongly counted as usable (false accept) | | 0 of 26 (tuning), 0 of 20 (held-out) |

**The honest number is 79.6%**, the held-out first run. The 70 of 70 and the
48 of 49 were reached by fixing the system against those same answers, so
they show the fixes work on known cases, not how it will do on new ones. The
one remaining miss is "I will let you know later", which the system reads as
off-topic and the label calls unclear.

### 2.2 Tests

568 tests pass, in a few seconds (382 before Day 30, 454 after Day 30, 554
after Day 31, 568 after Day 32).

| Screening test file | Tests |
|---|---|
| transcript_normalizer / transcript_processor | 51 / 17 |
| answer_understanding | 24 |
| screening_scoring | 32 |
| behavioral_signals | 29 |
| screening_report | 33 |
| screening_evaluation | 72 |
| edge_cases | 46 |
| call_flow | 54 |
| screening_demo | 14 |
| screening_question_bank | 16 |

Tests check that rules behave as designed. They do not prove the rules are
right for real speech. Several Day 31 tests were also checked by deliberately
breaking the code to confirm the tests catch it.

### 2.3 Sample reports (Day 28)

| Candidate | Job | Screening score | ATS score | Communication |
|---|---|---|---|---|
| Karthik Subramaniam | Financial Analyst | 0.9998 | 0.4086 | strong |
| Priya Nair | Sales Executive | 0.9034 | 0.369 | needs follow-up |
| Divya Menon | Digital Marketing | 0.7753 | 0.3873 | strong |

### 2.4 The Day 32 demo

| Call | What happened | Result |
|---|---|---|
| 1. Karthik, clean | All 10 answered; one follow-up on a missing skill | 100/100, ATS 41, 10 of 10 usable, risk: SAP FICO not confirmed |
| 2. Priya, messy | Bad line, silence, "what do you mean", Hindi numbers, city given for a yes/no, declined salary | 87/100, ATS 37, 8 of 10 usable. Found 6 vs 8 years disagreeing, Salesforce not on the resume. Salary shown as a choice not to answer, certifications missing |
| 3a. Divya, bad line | Very bad line; call ended after 2 captured answers | Retry planned at 2026-12-02 12:00, status Failed |
| 3b. Divya, retry | Asked only the 8 missing questions | 87/100, ATS 39, 9 of 10 usable, only certifications missing |

The demo found one real fault, which is now fixed: the report path read raw
text with the old Day 24 function, while the live call used the new
readable-answer layer. A "do mahine" answer was understood in the call but not
in the report. Both now use `safe_process_transcript`, and a test fails if
that is undone.

Read the Divya result with care. The report says "claimed on the call but not
on the resume: Google Ads, SEO". The README notes Divya as Google Ads
certified. This is more likely a gap in the Day 9 skill dictionary (already
noted in the README) than a discrepancy, so a recruiter should treat that
line as "check", not as "she lied". The system cannot tell the difference.

---

## 3. Production-readiness checklist

| Requirement | Status |
|---|---|
| Asks the PRD's screening questions (Phase 5) | Done, 8 jobs x 10 questions |
| Understands and scores answers | Done on text; accuracy on real speech unknown |
| AI screening report per candidate (Phase 5) | Done (JSON and Markdown) |
| Handles bad audio, silence, mixed language, crashes | Done on text; untested with real audio |
| Retry after 1 hour, configurable maximum, status values (Phase 3, 29) | Done as logic; nothing schedules a call |
| Office-time call window (Phase 3) | Done as logic; ignores weekends, holidays, time zones |
| Places calls, speech-to-text, text-to-speech (Phase 4) | **Not built** |
| Gender-based voice, language per job (Phase 4) | **Not built** |
| English, Hindi, Malayalam, Tamil (Phase 4) | **English only; Hindi numbers only partly** |
| Stores responses (Phase 5) | **Schema designed, nothing stored** |
| Shows results in recruiter dashboard (Phase 9) | **Not built** |
| Consent, recording compliance, audit logs (Phase 10, 25) | **Not built** |
| API for the portal | **Design only** (`API_DESIGN.md`) |
| Tested on real calls | **No** |
| Scoring weights and limits tuned on real data | **No, all defaults** |

**Verdict: not ready for real candidates.** It is ready for what comes next:
choosing a telephony and speech-to-text service, recording consented real
calls, and re-running this report on them.

---

## 4. Known limits that affect the numbers

- Every answer tested was typed by a developer. Real speech has
  mis-heard words, accents and run-on sentences that typed text does not.
- The held-out set is small (49) and written by the same person who built the
  system, so it may share the builder's blind spots.
- Confidence scores and noise markers come from the speech-to-text service,
  which is not chosen yet. The 0.5 cut-off is a guess.
- A bad line that never clears is scored as silence ("no answer given").
- Skill matching depends on the Day 9 skill dictionary, which is incomplete.
- Scores such as 100/100 on a clean call say the answers were complete and
  clear, not that the candidate is good. Hiring decisions are not made here.

## 5. What would change these conclusions

Real calls. About 20 to 50 consented calls, labelled by a recruiter, run
through `evaluation.py`, would replace the 79.6% estimate with a real
number and show which rules to fix first. The ordered list is in `HANDOVER.md`.