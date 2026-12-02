# Edge Cases and Failure Handling (Day 31, updated Day 32)

Days 24-30 assume the transcript is a clean piece of English text. A real
call is not like that. This note lists what can go wrong, how the system
notices, what it does, and what it cannot do yet.

Two new modules do the work:

- `screening_ai/edge_cases.py` -- decides whether an answer can be read at
  all, before any analysis, and never crashes (the error-handling framework).
- `screening_ai/call_flow.py` -- decides what the AI does next after each
  answer, and whether to call the candidate back (the retry and
  clarification logic).

They turn the design in `CONVERSATION_FLOW_DESIGN.md` (Day 29) into tested
code. PRD anchors: Phase 3 and Phase 29 (retry after 1 hour, maximum
attempts configurable, call status Answered / Missed / Failed, office-time
call window), Phase 4 (English, Hindi, Malayalam, Tamil; polite tone),
Phase 5 (speech-to-text and answer storage), Phase 64 (clear up doubts
without leading the candidate).

**What this is not:** there is still no audio, no telephony and no
speech-to-text in this repo. Everything below works on the text a
speech-to-text service would hand back. "Poor audio" means the transcript
says so. Nothing here can hear.

---

## 1. How an answer travels

```
raw text from speech-to-text (+ optional confidence score)
   |
   check_answer()            can it be read?
   |
   +-- no  -> an ordinary answer object with intent "no_answer" and an
   |          edge_case code saying why (never an exception)
   |
   +-- yes -> noise markers removed, Hindi number phrases converted
              (for the parser only, raw_text is never changed)
              -> Day 24 process_transcript -> Day 25 build_semantic_answer
   |
   decide_next_action()      what does the AI do now?
   |
   accept / follow_up / recover / skip_not_captured / end_call
```

`safe_build_answer()` wraps all of the left-hand side. If anything inside it
throws, the caller still gets a normal answer object back, with the code
`processing_error`.

---

## 2. The four cases in the brief

| Case | How it is noticed | What the system does | Recorded as |
|---|---|---|---|
| **Poor audio** | Speech-to-text confidence below 0.5, or a transcript that is only noise markers | Does not analyse the text. The AI says "Sorry, I didn't catch that, could you say it again?" (uses one attempt), then the easier question, then moves on | `low_confidence` or `unintelligible` |
| **Background noise** | Markers such as `[noise]`, `(background noise)`, `<static>` inside a transcript that also has real words | Markers are removed, the real words are read normally. Only when nothing but markers is left is it treated as a bad line | Answer read normally; marker count kept in the check |
| **Language mixing** | Hindi written in English letters (two or more known words), or English words next to native script | Read. Hindi numbers with a unit are converted for the parser: "paanch saal" = 5 years, "do mahine" = 2 months, "pandrah lakh" = 15 lakhs. Hindi filler words are ignored, "aur" is read as "and" | `language_mixed` flag |
| **Missing answers** | Nothing said, blank, or only punctuation | Silence path: gentle check, ask again, easier question, then "not captured". The question is asked again on the next call | `no_answer` |

A reply entirely in Devanagari, Tamil or Malayalam script cannot be read yet.
The AI asks once for a short answer in English, then moves on and records why.
It does not guess or translate.

---

## 3. Retry and clarification logic

All numbers are the Day 29 starting defaults and are configurable
(`DEFAULT_LIMITS` in `call_flow.py`). None has been tested on a real call.

**Per question**

| Situation | What the AI does | Uses an attempt? |
|---|---|---|
| Silence | Gentle check, then ask again slower, then the easier question | Gentle check: no. The other two: yes |
| Bad line / low confidence | "Could you say it again?", then the easier question | Yes |
| Answer cut off | "I think you got cut off, could you finish that?", then the easier question | Yes |
| Off-topic | "Let me come back to my question", then the easier question | Yes |
| Vague | The easier question once, then moves on | Yes |
| "Can you repeat that" | Repeats the question word for word | Not the first time |
| "What do you mean" | Explains with the easier wording | Not the first time |
| Asks something the AI cannot answer | "I'll note that down for the recruiter", then repeats the question | Not the first time |
| Confused a second time | Easier wording, now counted | Yes |
| Declines to answer (salary) | Accepted, not pushed, not retried later | No |

Attempts per question: 3 for a mandatory question, 2 for an optional one.
When attempts run out the question is recorded as **not captured** with a
plain-words reason, and the AI says "No problem, we can come back to that."

**Per call**

| Rule | Default |
|---|---|
| Follow-ups per question / per call | 1 / 3 |
| Unanswered questions in a row before the call ends politely | 3 |
| Hard cap on prompts in one call (so it can never loop) | 40 |
| Candidate says it is a bad time | End politely, retry later |
| Candidate asks to stop calling | End politely, no automatic retry |

**Retry (PRD Phase 3 and 29)**

- Call not answered, bad time, or line trouble: retry after **60 minutes**,
  moved into the office-time window (default 10:00-18:00) if it would land
  outside it. A retry at 17:30 becomes 10:00 the next morning.
- Stops at the maximum number of attempts (default 3, PRD says configurable).
- Call status uses the PRD wording: **Answered**, **Missed**, **Failed**.
- On the retry call, answers already captured are kept, a declined answer is
  respected, and only questions that ended "not captured" are asked again.

---

## 4. Safety fallbacks

| What could go wrong | Safety net |
|---|---|
| The answer text is not text at all (a number, a list) | `bad_input`, no crash |
| Our own code throws while processing an answer | Caught, logged with the stack trace, returned as `processing_error` |
| The flow function itself throws | Caught, the question is marked not captured, the call carries on |
| An answer arrives with an intent the flow does not know | Marked not captured and logged, never an exception |
| The candidate talks forever or confusion repeats | A hard prompt cap ends the call politely |
| Several questions fail in a row | The call ends politely and is retried, instead of pushing on |
| A candidate says "I'm not interested in relocating" | Not mistaken for "stop calling": only explicit phrases about the call count |

---

## 5. Worked example (it runs as a test)

| Candidate says | System decides |
|---|---|
| `[inaudible]` (experience) | Ask to repeat |
| "about seven years" | Accept, experience = 7 |
| "I'm in Bangalore right now" (location) | Follow-up: could you work from the job's city? |
| "haan ji, I can relocate" | Accept |
| "pandrah lakh" (salary) | Accept, 1,500,000 INR |
| (silence) (notice period) | Gentle check |
| "do mahine" | Accept, 60 days |

---

## 6. Honest gaps

- **No audio and no real confidence scores.** The 0.5 cut-off and every limit
  above are starting values. If the speech-to-text service returns neither
  noise markers nor a confidence score, a noisy line that produced wrong
  words is read as if it were right.
- **A bad line is scored like silence afterwards.** Day 25 has no intent for
  "the line was bad", so an unreadable answer is given `no_answer` and the
  Day 26 score and Day 28 report treat it as nothing said ("no answer
  given"). The reason is kept on the answer (`edge_case_reason`) and the flow
  retries such questions, so the final answer usually comes from a better
  attempt. When it does not, the report cannot yet say "bad line" instead.
  Fixing that means a new intent and changes to scoring and the report.
- **The report path now uses the same check (Day 32).**
  `generate_report_from_answers` calls `safe_process_transcript`, so the report
  reads an answer the same way the live call does. It still cannot say
  "bad line" in place of "no answer given" (see the point above).
- **Hindi is partly covered.** Only "number + unit" phrases are converted
  ("paanch saal"). Other Hindi words are noticed, not translated. Devanagari
  numerals are not read. Malayalam and Tamil are detected, not understood.
- **English call only.** The question bank and every line the AI says are in
  English, so a reply in another script is asked to be repeated in English
  rather than switched to that language (PRD Phase 4 needs the multilingual
  layer, not built).
- **"Asked to stop" and "bad time" use a short phrase list.** "I'm not
  interested in this job" is not recognised as withdrawing.
- **No loop, no telephony.** `decide_next_action` is a decision function. Nothing
  yet places a call, waits 5 seconds of silence, or speaks the lines.
- **Still design only from Day 29:** repeated-answer detection, and the two
  follow-ups that need the Day 26 and Day 27 checks to run during the call.
- **The retry window** is a plain hour check on a local time. It ignores
  weekends, holidays and the candidate's time zone.
- **Tested with hand-written cases only** (100 new tests, including one
  whole messy call), not with real calls.