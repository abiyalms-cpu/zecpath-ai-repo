# Screening System Test Report (Day 30)

**Goal:** check how well the screening pipeline from Days 24-28 really
handles what candidates say, compare it with human judgment, and fix the
biggest weaknesses, especially good answers being wrongly flagged.

**Short version:** on 70 reviewed answers the system matched the human label
46 times before the fixes and 70 times after. On 49 fresh answers it had
never been tuned on, it went from 32 correct to 39 on the first run after
the fixes, and to 48 once the remaining misses were also fixed. The honest
independent number is the 39, not the 70 or the 48. Details below.

---

## 1. How it was tested

- **Simulated calls.** There are still no real calls (no telephony, no
  speech-to-text), so "calls" are hand-written answers. They go through the
  real pipeline: `process_transcript` -> `build_semantic_answer`. The three
  Day 28 sample calls were also re-run through the whole pipeline to the
  final report.
- **Human judgment.** Every answer has a label a recruiter would give it:
  *usable*, *unclear*, *declined*, *asked to repeat/explain*, *off-topic* or
  *silence*. Where it makes sense it also has the value that should have been
  picked up (for example "15 LPA" should be 1,500,000).
- **Two sets of answers:**

| Set | Answers | Labels | Used to tune? |
|---|---|---|---|
| `labelled_answers.json` | 70 | Drafted by the developer, then reviewed by the project owner, who made no changes | Yes, the fixes were built against it |
| `holdout_answers.json` | 49 | Written and labelled before the system was run on them, by the developer only | No, not until after its first result was recorded |

- **Two measures that matter most:**
  - *False rejection:* a human says the answer is usable, but the system
    flagged it or kept the wrong value. A good candidate ends up looking weak.
  - *False accept:* a human says the answer is not usable, but the system
    counted it as answered.

Re-run any time from the repo root: `python -m screening_ai.evaluation`
(add `data/screening_eval/holdout_answers.json` for the second set).

---

## 2. Results

| | Before fixes | After fixes |
|---|---|---|
| **70 reviewed answers**: label matches human | 46 of 70 (65.7%) | 70 of 70 (100%) |
| False rejections | 18 of 44 usable (40.9%) | 0 of 44 |
| False accepts | 6 of 26 not usable (23.1%) | 0 of 26 |
| Values read correctly | 20 of 34 | 33 of 33 (see note) |
| **49 held-out answers**: label matches human | 32 of 49 (65.3%) | **39 of 49 (79.6%)** on the first run after the fixes |
| False rejections | 11 of 29 (37.9%) | 4 of 29 (13.8%) |
| False accepts | 3 of 20 (15.0%) | 3 of 20 (15.0%) |
| Held-out after a second round of fixes | | 48 of 49 (98.0%), 0 false rejections, 0 false accepts |
| Automated tests | 382 | 454 |

Notes:
- The **100% on the 70 answers is not evidence of real-world accuracy**. The
  fixes were written while looking at that set, so it was bound to pass.
- The **39 of 49 is the independent result**: the system had not been tuned
  on those answers. It is a real improvement over 32 of 49, but it also shows
  the system still missed about 1 in 5 fresh answers after the first round.
- The **48 of 49 is not independent** either, because the second round of
  fixes was made after looking at that set's misses.
- Values read correctly: one value check (the "I'm already in Mumbai" case)
  was removed because the first fix for it was wrong, see section 3.

---

## 3. What was wrong and what was fixed

All fixes are in `screening_ai/transcript_normalizer.py` and
`screening_ai/answer_understanding.py`, with small changes in scoring,
behavioral signals and the report so the new answer types do not break them.

**Numbers**
- "about seven years", "around eight years of experience in total", "a
  little over five years" lost the number or were marked vague. Fixed.
- "six and a half years" now reads 6.5.
- "eighteen months" was recorded as **18 years**. Now 1.5.
- "two decades" -> 20. "fresher, no experience" and "this is my first job" -> 0
  (only when no number was said).
- "a few years" and "quite a lot" are still, correctly, not turned into a number.

**Salary**
- "15 LPA" was stored as 15 and "20k per month" as 20 (the unit was lost).
  Now 1,500,000 and 20,000. "fifteen lakhs" said in words now reads too.

**Notice period**
- "a month", "a week", "next week" were not understood. Now 30, 7 and 7 days.

**Yes / no**
- "not sure" was being read as **"no"**, because the check only looked at the
  first letters. Fixed, and "november" would have done the same.
- "haan ji" and "nahi" (Hindi) are now understood.
- A conditional answer ("not really, but maybe if the package is good") is no
  longer recorded as a plain "no". It is flagged for a follow-up.

**Answer intent**
- *Declining to answer* ("I'd rather not say right now") was marked
  off-topic. It is now its own intent, `declined`: accepted, not a failure,
  and scored 0.5 on completeness instead of being treated like silence.
- *Confusion* ("what do you mean", "can you repeat that", or anything with a
  question mark) was counted as a real answer. It is now its own intent,
  `clarification_request`. This is the "confusion" case from the Day 29 design.
- Short qualifications ("MBA", "B.Tech", "MCA from Anna University") were
  marked vague for having fewer than four words. Now accepted.
- A skills answer that names none of the required skills but is a real answer
  ("none of these", "Tableau and Python") was marked vague. Now answered, with
  an empty skill list. "I have worked on a lot of things" is still unclear.
- Deflections ("as per company norms", "whatever is standard in the
  industry", "I'd have to think about it") are now vague instead of off-topic.
- "hmm... uh..." is now treated as silence.
- "I'm in Bangalore right now" is now an answer, but **not** recorded as a
  yes. My first fix for this counted "I'm already in Mumbai" as yes, which
  would be wrong whenever the job is not in Mumbai. It was caught while
  reviewing the held-out results and removed.

**A real sample changed.** On the Day 28 sample report for Divya Menon, the
education answer "B.Com" had been marked vague. That was one of these false
rejections. Her screening score moves from 76 to 78 out of 100, and the line
"Education answer was vague" is gone from her risks. The other two sample
reports are unchanged. The report files in `data/screening_reports/` were
regenerated.

---

## 4. Threshold check

The one threshold that directly caused false rejections is the minimum
number of words for an answer to count as real (`_MIN_WORDS_FOR_SUBSTANCE`).
Tested with both sets:

| Minimum words | 70 answers correct | 49 answers correct | False rejections (49) |
|---|---|---|---|
| 2 | 68 | 47 | 0 |
| 3 | 68 | 48 | 0 |
| **4 (kept)** | **70** | **48** | **0** |
| 5 | 70 | 48 | 1 |
| 6 | 70 | 47 | 1 |

The existing value of 4 was already the best or tied-best, so it was kept.

**Not tuned:** the report's score bands (80 = strong, 50 = low), the Day 26
question weights and the Day 27 contradiction tolerance. Tuning them needs a
human verdict for whole calls, and none exist. Changing them without that
would be guessing.

---

## 5. What is still wrong or not covered

- **One miss left in the held-out set:** "I will let you know later" is
  marked off-topic, because "you know" is stripped as a filler word even
  inside "let you know".
- **Salary ranges keep one end.** "between 12 and 15 lakhs" is stored as 15
  lakhs (and "ten to twelve lakh" as 12). The range is not kept.
- **Salary has no period.** "20k per month" and "20k" are both stored as
  20,000 with no note that one is monthly.
- **Location is not compared to the job's city.** "I'm in Bangalore" is
  accepted as an answer, but whether that satisfies the job is not checked.
- **Confusion detection depends on the speech-to-text** adding question
  marks, plus a short phrase list. Unusual wording will be missed.
- **Repeated-answer detection** from the Day 29 design is still not built.
- **English with a little Hindi only.** Other languages are not covered.
- **Skills are matched by name only**, as before.
- **Small, hand-written data.** 119 answers, labels from one drafter and at
  most one reviewer, no real calls. This catches obvious misses. It cannot
  say how the system will do with real candidates.
- **"Improved AI models"** here means improved rule sets. The system is
  still rule-based, not a trained model, by design: every decision can be
  traced to a rule.