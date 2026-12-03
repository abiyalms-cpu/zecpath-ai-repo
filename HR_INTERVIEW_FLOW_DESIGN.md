# HR Interview Engine: Flow Design (Day 33)

This note designs the AI HR interview: what it asks, in what order, what it
remembers while it runs, and when it may ask a follow-up. Three small
modules back it, so the design is checked by tests, not only described.

PRD anchors: Phase 15 (AI HR Interview Question Engine: the question
categories, dynamic follow-ups, adaptive questioning), Phase 14 (the AI
interviewer's voice), Phase 16, 17 and 20 (communication score, aptitude,
scoring and decision). The question side is in `HR_QUESTION_BANK_ARCHITECTURE.md`.

**What this is not.** There is no voice, no video and no scoring here. The
interview is a text design: it says what to ask and what to store. Nothing asks,
listens or speaks yet. The follow-up prompts are fixed sentences, not
answers generated from what the candidate said (the PRD wants dynamic ones).

---

## 1. The structure

```mermaid
flowchart TD
  subgraph IN["What the interview starts from"]
    JD["Job description<br/>role title, job id"]
    RES["Resume data<br/>total months of experience"]
  end

  subgraph GEN["Question generator"]
    LVL["Level<br/>fresher or experienced"]
    RT["Role type<br/>technical or non-technical"]
    SLOTS["11 question slots<br/>each with variants"]
    BANK["HR question bank<br/>11 ordered questions"]
  end

  subgraph STATE["Interview state (one JSON dict)"]
    QID["Question ID<br/>where the interview is"]
    CAP["Response capture<br/>raw text, cleaned text, status"]
    FU["Follow-up eligibility<br/>rule and reason"]
  end

  subgraph PH["Conversation phases"]
    P1["1 Introduction"]
    P2["2 Core HR questions"]
    P3["3 Role-based evaluation"]
    P4["4 Closing"]
  end

  JD --> RT
  RES --> LVL
  LVL --> SLOTS
  RT --> SLOTS
  JD -->|"role title"| SLOTS
  SLOTS --> BANK
  BANK --> QID
  QID --> CAP
  CAP --> FU
  FU -->|"eligible: ask one fixed prompt"| CAP
  FU -->|"not eligible: next question"| QID
  P1 --> P2 --> P3 --> P4
  QID -->|"phase follows the current question"| PH

  READ["Readable-answer check<br/>from the screening call (Day 31)"] -.-> CAP

  NOT["Not built yet:<br/>voice and video (Phase 11-14)<br/>scoring (Phase 16, 17, 20)<br/>dynamic follow-ups (Phase 15)"]
  PH -.-> NOT

  classDef built fill:#faf7f2,stroke:#b3261e,color:#1c1b1a;
  classDef notbuilt fill:#fff,stroke:#999,color:#5b5650,stroke-dasharray: 4 3;
  class JD,RES,LVL,RT,SLOTS,BANK,QID,CAP,FU,P1,P2,P3,P4,READ built;
  class NOT notbuilt;
  style IN fill:#fff,stroke:#e7e2da
  style GEN fill:#fff,stroke:#e7e2da
  style STATE fill:#fff,stroke:#e7e2da
  style PH fill:#fff,stroke:#e7e2da
```

The three boxes in the middle are the three things the brief asks the state to
hold. Every part drawn solid exists as code with tests. The dashed box lists what
the PRD expects and is not built.

---

## 2. The brief against the PRD

| Brief (Day 33) | PRD Phase 15 | What was built |
|---|---|---|
| Self-introduction | Self introduction | `self_introduction` |
| Career journey | Career background | `career_journey` |
| Strengths & weaknesses | Strengths & weaknesses | `strengths_weaknesses` |
| Teamwork & culture fit | Teamwork & culture fit | `teamwork_culture_fit` |
| Career goals | (not listed) | `career_goals`, from the brief |
| Availability & commitment | Availability & commitment | `availability_commitment` |
| (the phase "Role-based evaluation" needs questions) | Role-specific HR questions | `role_fit`, the one extra category |

`role_fit` is the only category that is not in the brief's own list. The
brief names a "Role-based evaluation" phase but no category to fill it, and the
PRD lists "role-specific HR questions", so a seventh category covers it.

---

## 3. The four conversation phases

| # | Phase | Categories | Questions | What happens |
|---|---|---|---|---|
| 1 | Introduction | self_introduction | 1 | The AI says the opening line, then asks the candidate to introduce themselves |
| 2 | Core HR questions | career_journey, strengths_weaknesses, teamwork_culture_fit, career_goals, availability_commitment | 8 | The general HR questions, the same for every role |
| 3 | Role-based evaluation | role_fit | 2 | Questions about this job: why it interests them, what is hard about it |
| 4 | Closing | none | 0 | The AI says a fixed thank-you line and the interview is marked completed |

11 questions in all. The phase is not stored separately from the questions: it is
the phase of the question the interview is on, so the two can never disagree. After
the last question the state moves to `closing` and its status becomes `completed`.

The opening and closing lines are in `interview_ai/hr_categories.py`. Nothing
says them yet. They are plain wording on purpose, and say nothing about recording
or consent (PRD Phase 25 covers consent).

---

## 4. The interview state

One interview is one plain dict. It can be stored as JSON and picked up again.

| Field | What it holds |
|---|---|
| `interview_id`, `candidate_id`, `job_id` | Who and what this interview is for |
| `question_ids` and `current_index` | **Question ID.** The ordered question ids, and where the interview is in them |
| `phase`, `status` | The current phase, and `in_progress` or `completed` |
| `responses` | **Response capture.** One entry per question that was asked (below) |
| `follow_ups_used` | How many follow-ups have been asked in the whole interview |
| `limits` | The follow-up limits and the answer length rule (below) |

A stored response (real output, after a short answer and one follow-up):

```json
{
  "question_id": "hr_sde_ii_career_journey_01",
  "raw_text": "I started at a small startup.",
  "normalized_text": "I started at a small startup.",
  "value": "I started at a small startup.",
  "status": "answered",
  "edge_case": null,
  "word_count": 6,
  "follow_ups": [
    {"prompt": "What was the most important thing you learned along the way?", "raw_text": null}
  ]
}
```

- `raw_text` is exactly what was said and is never changed.
- `status` is `answered`, `no_answer` (silence) or `unreadable` (a noisy line,
  low speech-recognition confidence, or text that is not text). `edge_case`
  holds the reason when it is unreadable.
- Answers are read with the same readable-answer check the screening call uses
  (`screening_ai/edge_cases.py`), so a bad line is recorded, not a crash.
- The reply to a follow-up is stored beside the first answer, never over it.

---

## 5. Follow-up eligibility

After an answer, the AI may ask one more thing about it. The rule is a short
list of checks, run in this order, and the reason is always the first check that
fails, so it can be shown to a person.

| Order | Check | If it fails, the reason |
|---|---|---|
| 1 | An answer has been recorded | no answer has been recorded yet |
| 2 | The question takes a follow-up at all | this question does not take a follow-up |
| 3 | The answer is readable | there is no readable answer to follow up on |
| 4 | Fewer than 1 follow-up already on this question | a follow-up was already asked for this question |
| 5 | Fewer than 4 follow-ups in this interview | the follow-up limit for this interview is reached |
| 6 | The answer is under 20 words | the answer was already detailed |

Pass all six and it is eligible, with the reason "the answer was short". Questions
about availability and the opening introduction never take a follow-up. The
others each have one fixed prompt (for example "Could you give me a specific
example of that?"). The limits (1, 4 and 20) are starting values and can be set
per interview. They have not been tested on real interviews.

---

## 6. How one question runs

```
say the question
candidate answers          -> record_response()       stored, status set
if the answer was not readable: (design only) ask again, as the screening call does
follow_up_eligibility()    -> eligible?
   yes -> start_follow_up() -> say the fixed prompt -> record_follow_up_response()
   no  -> go on
advance()                  -> next question, phase updated, or closing
```

`say`, "listen" and the re-ask are not written: they need the voice layer. The
three functions in the code (`record_response`, the follow-up pair and
`advance`) are what that layer would call.

---

## 7. What it reuses and what it does not touch

- Reuses: the readable-answer check from Day 31, the resume's experience
  figure (Day 10) for the candidate's level, and the job-to-profile map from the
  ATS scoring (Day 13) for the role type.
- Does not touch: the screening call (`screening_ai/`). That is a separate
  7-category call about resume facts and logistics. The HR interview asks about the person.
- Not connected to the decision engine. The HR answers are stored, not scored
  (PRD Phase 16, 17 and 20).

---

## 8. Honest gaps

- **Design and rules only.** No voice, video or camera (PRD Phase 11 to 14), no
  scoring of answers (16, 17, 20), and no integration with the scoring engine.
- **Follow-ups are not dynamic.** One fixed prompt per question, chosen by answer
  length. PRD Phase 15 asks for follow-ups generated from the content of the
  answer, and for adaptive questioning. That needs real language understanding
  and is not built. Length is a weak proxy: a long empty answer gets no follow-up
  and a short complete one does.
- **A bad line is recorded but not recovered.** The screening call has retry
  and re-ask logic (`screening_ai/call_flow.py`). It is not wired into the HR
  interview.
- **Never tried on a person.** The questions, the 20-word rule and the limits were
  written and tested by the developer only, with hand-written answers.
- **English only**, and the opening and closing lines are not said by anything.
- **Resume fields are assumed.** The level needs the resume's experience figure;
  with none on file the builder refuses and asks the caller to choose.