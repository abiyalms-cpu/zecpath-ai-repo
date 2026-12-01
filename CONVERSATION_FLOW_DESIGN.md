# AI Screening Call - Conversation Flow Design (Day 29)

This note defines how the AI behaves during a screening call: what it does
after each answer, what it does when an answer goes wrong, and when it gives
up politely. It started as a **design** (Day 29). Nothing here makes or
answers a real call yet (`screening_ai/call_handler.py` is still the Day 1
stub), and the call flow is not wired into the report pipeline.

**Updated after Day 30 testing.** Two of the ideas below (confusion and
declining to answer) are now recognised by the Day 25 intent detector and
were tested on 119 labelled answers. The sections affected say so. See
`SCREENING_SYSTEM_TEST_REPORT.md`.

**Updated after Day 31.** The decision rules in Sections 3, 4, 6 and 7
(what the AI does after each answer, the attempt limits, when the call ends,
the retry rule) now exist as tested code in `screening_ai/call_flow.py`, with
bad-line and language handling in `screening_ai/edge_cases.py`. The code only
decides; it does not place or run a call. See `EDGE_CASE_HANDLING.md`.

It is built on what already exists:

| Need | Where it comes from |
|---|---|
| The questions, their category, type, mandatory flag | `data/screening_questions/<job>_questions.json` (Day 21-23) |
| Silence, interruption, cut-off answers | Day 24 flags: `silence_detected`, `interrupted`, `partial_answer` |
| answered / vague / off_topic / no_answer / partial_answer | Day 25 `classify_intent()` |
| Contradictions, hesitation | Day 27 `behavioral_signals.py` |
| "Not captured" gaps shown to the recruiter | Day 28 report, "Missing data" |

PRD anchors: **Phase 5** (the common questions and answer analysis),
**Phase 4** (polite, natural, slang-friendly tone), **Phase 15** (dynamic
follow-up questions), **Phase 3** (call not attended: retry after 1 hour,
maximum attempts configurable).

---

## 1. Call decision tree

```
Call connects
 |
 +-- Nobody answers / call fails ---------> Phase 3 handles this: retry after 1 hour
 |
 +-- Candidate answers
      |
      Greeting: who we are, why we are calling, ask "is this a good time?"
      |
      +-- Not a good time ---------------> end politely, retry later (Section 6)
      |
      +-- Yes
           |
           For each question, in order:
           |
           Ask it
           |
           Listen
           |
           Check the answer
           |
           +-- Usable answer
           |     |
           |     +-- A follow-up trigger fires? --> ask ONE follow-up (Section 5)
           |     +-- Otherwise -----------------> next question
           |
           +-- Something went wrong (silence, confusion, vague,
           |   off-topic, cut-off, repeated)
           |     |
           |     +-- Attempts left? ------------> recover (Sections 3 and 4)
           |     +-- No attempts left ----------> mark "not captured", next question
           |
           +-- 3 questions in a row ended "not captured"
                 -------------------------------> end politely, retry later

      All questions done --> thank the candidate, close the call
```

The AI never argues with a candidate, never repeats a question more than the
limits below allow, and never makes the candidate feel tested. If something is
not working, it moves on and lets the report show the gap.

---

## 2. Conversation state machine

```mermaid
stateDiagram-v2
    [*] --> Greeting
    Greeting --> AskQuestion: candidate agrees to talk
    Greeting --> EndedRetry: not a good time or no response
    AskQuestion --> Listening
    Listening --> Evaluate: candidate finishes speaking
    Evaluate --> NextQuestion: usable answer, no follow-up needed
    Evaluate --> FollowUp: usable answer, trigger fires
    Evaluate --> Recover: silence, confused, vague, off-topic, cut-off, repeated
    FollowUp --> Listening
    Recover --> Listening: re-ask, explain, or fallback question
    Recover --> NextQuestion: attempts used up, mark not captured
    Recover --> EndedRetry: 3 failed in a row, line dropped, or asks to stop
    NextQuestion --> AskQuestion: more questions left
    NextQuestion --> Closing: all questions done
    Closing --> EndedComplete
    EndedComplete --> [*]
    EndedRetry --> [*]
```

| State | What the AI is doing | Moves on when |
|---|---|---|
| Greeting | Introduces itself, says why it is calling, checks it is a good time | Candidate agrees, or asks to be called later |
| AskQuestion | Says the question from the question bank | Immediately goes to Listening |
| Listening | Waits for the candidate to speak | Candidate finishes, or the silence limit passes |
| Evaluate | Checks the answer using the Day 24 flags and Day 25 intent | Always leaves to one of the next states |
| FollowUp | Asks one short follow-up about what was just said | Goes back to Listening |
| Recover | Picks the right recovery line from Section 3 or 4 | Goes back to Listening, or gives up on this question |
| NextQuestion | Records the result (answered or not captured) and picks the next question | More questions left, or none |
| Closing | Thanks the candidate, says what happens next | Call ends |
| EndedComplete | Call finished normally | - |
| EndedRetry | Call ended early, answers so far are kept | Phase 3 schedules the next attempt |

---

## 3. Handling the three cases the brief names

### Silence

- **How it is recognised:** Day 24 `silence_detected`, or an answer that
  becomes empty after filler words are removed. Intent `no_answer`.
- **Silence limit before the AI speaks again:** 5 seconds (a starting
  value, to be tuned on real calls).
- **Recovery, in order:**
  1. Gentle check: "Hello, are you still there? Take your time."
  2. Re-ask the same question once, slower and shorter.
  3. If still silent, use the fallback question (Section 4).
  4. Still silent: mark **not captured**, say "No problem, we can come back
     to that," move on.
- Silence is never described to the candidate as "you didn't answer". It
  could be a bad line or a thinking pause.

### Confusion

- **How it is recognised (built in Day 30):** Day 25's `classify_intent()`
  now returns `clarification_request` when the answer is really a question
  or a request: "what do you mean", "can you repeat that", "pardon", "I
  didn't catch that", or anything with a question mark in it. It is a short
  phrase list plus the question mark, so it depends on the speech-to-text
  adding punctuation and will miss unusual wording.
- **Recovery:**
  1. "Can you repeat that" -> say the question again, word for word. This
     does **not** count as an attempt.
  2. "What do you mean" -> explain the question once in simpler words (the
     fallback wording in Section 4). This does **not** count as an attempt
     the first time.
  3. Confused a second time on the same question -> counts as an attempt and
     the AI offers an easier version, or moves on.
- The candidate is never made to feel they asked something silly: "Sure, let
  me put that another way."

### Repeated answers

There are two different situations, and they need different handling.

| Situation | Example | What the AI does |
|---|---|---|
| Same useful answer given again for a new question | Asked about experience, then asked about the role, candidate says "seven years" again | Accept it. Say "Got it, thanks, I have that." Ask the new question in a way that needs something different. If it was already answered, skip the question. |
| Same non-answer given again | "I don't know" twice on the same question | Stop pushing. Mark **not captured**, say "That's alright," move on. |

- **How it is recognised:** the cleaned answer text is the same as, or very
  close to, the previous answer. A close-enough threshold is a starting
  value to be tuned on real calls.
- Repeating a question to a candidate who has already given the same
  non-answer is the single fastest way to annoy them, so the AI does not.

---

## 4. Fallback questions

When a first attempt fails, the AI asks an easier version rather than the
same words again. One fallback per category:

| Category | Original (from the question bank) | Fallback when it fails |
|---|---|---|
| introduction | "Could you briefly introduce yourself..." | "Just tell me your name and what kind of work you do right now." |
| education | Highest qualification and field | "What was the last degree or course you completed?" |
| experience (number) | Total years of experience | "Roughly how many years have you been working, even if it is not exact?" |
| skills (list) | Which of the listed skills have you used | "Of the tools in this job, which ones have you used? Even one or two is fine." |
| location (yes/no) | Based in / willing to relocate to the job city | "Would it be possible for you to work from that city?" |
| salary (currency) | Expected salary | "Even a rough range is fine, there is no wrong answer." |
| notice_period (duration) | How soon can you join | "Roughly how many weeks would you need before you could join?" |

Notes:
- The fallback keeps the same `expected_answer_type`, so the answer is still
  parsed by the same Day 24 normalizer.
- If the candidate **declines** to answer salary ("I'd rather discuss that
  later"), that is accepted as a valid choice and the AI moves on without
  pushing. It is not treated as a failure. Since Day 30 this is its own
  intent, `declined`, scored 0.5 on completeness (not 0, which is for
  silence) and shown in the report as "not captured (candidate chose not to
  answer)".
- "Negotiable", "as per company norms" and "whatever is standard" are **not**
  declining. They are deflections and still get the fallback ("even a rough
  range is fine").
- Fallback lines above are English only for now (the question bank's
  `language` field is `en` throughout).

---

## 5. Follow-up triggers

A follow-up is asked only when an answer was **usable but left something
important unclear**. One follow-up per question, at most 3 per call, so the
call stays short. If the follow-up is also unclear, the AI moves on.

| Trigger | Follow-up | Signal available today? |
|---|---|---|
| Vague answer to a number question ("a few years") | "Could you give me a rough number of years?" | Yes, Day 25 intent `vague` |
| Skills answer matches none of the job's required skills | "Have you worked with any of these: <required skills>?" | Yes, Day 25 skills match |
| A required skill was not mentioned at all | "The role also needs <skill>. Have you used it?" | Yes, Day 28 `required_not_claimed` logic |
| Experience given differs a lot from the resume | "Your resume shows about <X> years. Is that right?" | Partly: Day 26 compares after the call, a live check is not built |
| Two answers disagree on years (e.g. 6 vs 8) | "Earlier you mentioned six years, now eight. Which is right?" | Partly: Day 27 finds this after the call, a live check is not built |
| Candidate says where they are ("I'm in Bangalore right now") instead of yes or no | "Just to confirm, could you work from <job city>?" | Yes, since Day 30: Day 25 counts it as an answer but leaves the yes/no value empty |
| Notice period is long, or salary is far above the band | No follow-up. Recorded and shown in the report. | - |

The last row is deliberate: the AI is a screener, not a negotiator. The
hire / hold / reject decision belongs to the decision engine (Phase 20 and
later), so the call does not try to bargain or judge.

The two "partly" rows are designs that would need the Day 26 and Day 27
checks to run during the call instead of after it. Today they run after.

---

## 6. Polite failure and retry logic

### Limits (all configurable, values below are starting defaults)

| Setting | Default | Why |
|---|---|---|
| Attempts per mandatory question | 3 (original + 2 recoveries) | Mandatory answers matter most |
| Attempts per optional question | 2 (original + 1 recovery) | Not worth pushing |
| Follow-ups per question | 1 | Keeps the call natural |
| Follow-ups per call | 3 | Keeps the call short |
| Failed questions in a row before ending the call | 3 | Something is clearly wrong |
| Silence limit | 5 seconds | A normal thinking pause is shorter |
| Call-level retry delay | 60 minutes | PRD Phase 3 |
| Call-level maximum retry attempts | configurable (PRD says configurable) | PRD Phase 3 |

In the current question banks, 7 of the 10 questions are mandatory and 3 are
optional. These numbers have not been tested on real calls.

### When the AI ends the call early

| Reason | What the AI says (English) | What is recorded |
|---|---|---|
| Candidate says it is a bad time | "No problem at all, we'll call you back a bit later. Thanks for your time." | Retry in 60 minutes |
| 3 questions failed in a row | "Sorry, the line doesn't seem great. We'll try you again shortly. Thank you for your patience." | Call incomplete, retry in 60 minutes |
| Candidate asks to stop | "Of course, thank you for your time. Take care." | Call ended by candidate, no automatic retry unless recruiter asks |
| Line drops mid-call | (nothing, line is gone) | Answers so far kept, last answer flagged `interrupted` by Day 24, retry in 60 minutes and start from the first unanswered question |

### What happens to the answers

- Answers already captured are **kept**. A retry call does not re-ask them.
- A question that ended "not captured" is retried on the next call.
- If every attempt is used up and mandatory answers are still missing, the
  Day 28 report lists them under **Missing data** with the reason, so the
  recruiter can decide. The AI does not guess.

---

## 7. Error-handling flow

| What goes wrong | How it is noticed | What the AI does |
|---|---|---|
| Speech-to-text returns nothing or garbage | Empty or unreadable transcript while the line is open | Say "Sorry, I didn't catch that, could you say it again?" Treated as a recovery attempt, not as silence by the candidate. |
| Candidate answers a different question | Day 25 intent `off_topic` | "Thanks for sharing that. Let me come back to my question..." then re-ask once. |
| Answer cut off | Day 24 `partial_answer` or `interrupted` | "Sorry, I think you got cut off, could you finish that?" |
| Candidate speaks in another language | Reply not in the call language | If the job allows that language, offer to switch. Otherwise carry on and note it. (Needs multilingual support from Phase 4, not built.) |
| Candidate asks something the AI cannot answer ("What is the salary?") | A question that is not a request to repeat or explain | "I'll note that down for the recruiter." Then return to the question. |
| Candidate is rude or upset | Not detected by any current signal | Out of scope for now. The "asks to stop" rule applies if they ask to end it. |
| Noisy or dropped line | Repeated empty transcripts, or call disconnect | After 3 failed questions in a row, end politely and retry (Section 6). |

---

## 8. Honest gaps

- **The state machine is only half built.** Since Day 31 the decision for
  each answer (recover, follow up, give up, end the call, retry later) is
  code, in `screening_ai/call_flow.py`. The loop that actually runs a call
  through the states does not exist, because there is no telephony yet.
  Answer-level detection is in `screening_ai/answer_understanding.py`.
- **No real call or audio.** There is still no telephony and no speech-to-text.
  Everything above works on text transcripts.
- **Confusion is built, repeat detection is not.** Confusion and declining
  are recognised by Day 25 (phrase list plus question mark, not a trained
  model) and were tested on 119 hand-written answers, not real calls.
  Repeated-answer detection is still a design only: it would be a text
  comparison against the previous answer, and its "close enough" threshold
  needs real calls to tune.
- **Two follow-ups need a live check.** The experience-vs-resume and
  years-disagree follow-ups use Day 26 and Day 27 logic that today runs
  after the call.
- **Every number is a starting default.** Silence limit, attempt counts,
  and the 3-in-a-row rule have not been tested with real candidates.
- **English only.** Fallback and closing lines exist in English. Other
  languages (Phase 4) are not written.
- **Scheduling is only a rule.** "Retry in 60 minutes" works out the next call
  time in `plan_call_retry()` (Day 31). The engine that actually places the
  next call is a later phase.
- **Rudeness and abuse are not handled** beyond "candidate asks to stop".