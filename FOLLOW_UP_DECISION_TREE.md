# HR Interview Follow-Up: Decision Tree (Day 34)

How the HR interview decides, after each answer, whether to ask one more thing
and what to ask. The tree is the order of the checks in
`interview_ai/hr_follow_up_engine.py`; every branch has a test. The bigger
picture (the pieces, the state, the limits) is in
`ADAPTIVE_QUESTIONING_FRAMEWORK.md`.

PRD anchors: Phase 15 (AI HR Interview Question Engine: dynamic follow-up
questions, adaptive questioning based on responses). Phase 39 is the same idea for
the technical round and is a later day.

**What this is not.** It does not ask, listen or speak, and it does not score
answers. It reads the wording of an answer and chooses one of a small set of
fixed prompts. It does not write a new question from what the candidate said.

---

## 1. The tree

```mermaid
flowchart TD
  START["Candidate answers a question"] --> G1{"Question takes<br/>follow-ups and an<br/>answer is recorded?"}
  G1 -->|no| STOP["No follow-up<br/>(reason is written down)"]
  G1 -->|yes| G2{"Limits reached or<br/>a follow-up still<br/>waiting for a reply?"}
  G2 -->|yes| STOP
  G2 -->|no| G3{"Answer readable?"}
  G3 -->|no| STOP
  G3 -->|yes| G4{"Easing off?<br/>Last 2 answers weak"}
  G4 -->|yes| STOP
  G4 -->|no| READ["Read the latest answer"]

  READ --> Q1["incomplete or vague"]
  READ --> Q2["no example"]
  READ --> Q3["simple"]
  READ --> Q4["confident"]

  Q1 --> T1["Clarification, then example<br/>(easier)"]
  Q2 --> T2["Example, then deepening"]
  Q3 --> T3["Deepening<br/>(deeper probe)"]
  Q4 --> T4["Scenario<br/>(harder, what-if)"]

  T1 --> F{"No-repeat rules:<br/>trigger used on this question?<br/>example already given?<br/>prompt already asked?<br/>same trigger twice in a row?"}
  T2 --> F
  T3 --> F
  T4 --> F

  F -->|"one is left"| ASK["Ask it, then read the reply<br/>(back to Read, 2 per question)"]
  F -->|"none left"| STOP
  ASK -.-> READ

  classDef built fill:#faf7f2,stroke:#b3261e,color:#1c1b1a;
  classDef stop fill:#fff,stroke:#999,color:#5b5650,stroke-dasharray: 4 3;
  class START,G1,G2,G3,G4,READ,Q1,Q2,Q3,Q4,T1,T2,T3,T4,F,ASK built;
  class STOP stop;
```

The dotted arrow is the loop: a follow-up reply is read the same way as the
first answer, so the next step depends on how the candidate answered the
follow-up, not only on the first answer.

---

## 2. The gates (the first four boxes)

Run in this order. The first one that stops the engine gives the reason, written
in plain words so a person can see why nothing was asked.

| Order | Check | Reason when it stops |
|---|---|---|
| 1 | An answer has been recorded | no answer has been recorded yet |
| 2 | The question takes a follow-up at all | this question does not take a follow-up |
| 3 | No earlier follow-up is waiting for its reply | a follow-up is still waiting for its reply |
| 4 | Fewer than 2 follow-ups on this question | the follow-up limit for this question is reached |
| 5 | Fewer than 6 follow-ups in the interview | the follow-up limit for this interview is reached |
| 6 | The latest answer is readable | there is no readable answer to follow up on |
| 7 | Not easing off | easing off: the last 2 answers were also weak |

Checks 3 to 5 are drawn as one box ("limits reached or a follow-up still waiting").
Easing off only applies to the first follow-up on a question. It means the
last 2 questions that take follow-ups both had a weak first answer (incomplete,
vague or unreadable); the engine then stops pressing and lets the interview move
on. Questions that take no follow-up (the introduction and the two availability
questions) are skipped when counting.

---

## 3. Reading the answer, and the trigger it leads to

The answer is put into one of five groups (a sixth, `none`, is "not readable"
and stops at gate 6). The reasons are in `hr_answer_analysis.py`.

| The answer was | How it is recognised | Triggers tried, in order | Difficulty |
|---|---|---|---|
| **incomplete** | under 8 words | clarification, then example | easier |
| **vague** | a vague phrase ("not sure", "it depends") or 2 hedges, with no example | clarification, then example | easier |
| **no example** | clear enough, but no number, event or "I built..." | example, then deepening | same level, then deeper |
| **simple** | concrete but short (under 25 words), or lightly hedged, or lots of filler words | deepening | deeper |
| **confident** | 25 words or more, concrete, no hedging, not mostly filler | scenario | harder |

This is the brief's "simple responses give a deeper probe, confident responses
give a scenario-based follow-up". The three triggers the brief names
(clarification, deepening, example-based) are the first three; "scenario" is the
fourth, for confident answers.

Each trigger has one prompt per question slot. For the career journey question:

| Trigger | Prompt |
|---|---|
| clarification | I want to be sure I follow. Could you walk me through that again, step by step? |
| example | Could you pick one project or role from that and tell me what you actually did in it? |
| deepening | What was the most important thing you learned along the way? |
| scenario | Suppose you joined a team that works very differently from what you are used to. How would you settle in? |

---

## 4. The no-repeat rules (the last diamond)

A trigger in the list is skipped, and the next one tried, when:

| Rule | Why |
|---|---|
| It was already used on this question | The same question is not probed the same way twice |
| It is "example" and the candidate already gave one | Do not ask for what was already said |
| Its prompt was already asked in this interview | No sentence is said twice, even on a different question |
| The same trigger was used on the last 2 follow-ups in a row | The interview should not feel like one repeated question |

If every trigger in the list is skipped, nothing is asked, and the reason lists
what was skipped and why.

---

## 5. Real examples

All of these were produced by the code. The Software Engineer interview for
`sde_ii`, experienced level.

**A vague answer that becomes clear.** The question is "Walk me through your
career so far, and what led you to move from one role to the next."

| Step | What happened |
|---|---|
| Answer | "It depends on the situation and I am not sure what to say about it really" |
| Read as | vague. Reason: it used a vague phrase: "not sure" |
| Asked | clarification: "I want to be sure I follow. Could you walk me through that again, step by step?" |
| Reply | "In my first job I built the billing service for a startup with three developers, and I handled the database design and the testing, which taught me to plan before coding." |
| Read as | confident. Reason: it was 31 words, concrete, with no hedging |
| Asked | scenario: "Suppose you joined a team that works very differently from what you are used to. How would you settle in?" |

The second follow-up is a scenario, not a second clarification, because the reply
was read on its own. The question is now at its limit of 2.

**A simple answer.** To "What would you say are your two or three strongest
points?", the answer "I built a small billing app in my final year project with
two friends" (14 words, concrete) reads as simple, so the engine asks the
deepening prompt "How has that strength helped you in your work or studies?"

**Nothing left to ask.** After "I built an app" the engine asks for a
clarification. The reply "It was small" is still short, but an example was
already given and the clarification was already used, so the decision is: *no
suitable follow-up is left for this answer (clarification: already asked on this
question; example: the candidate already gave one)*.

**Easing off.** Two weak answers in a row (for example "I am not sure about
that" to the next two questions) mean the third is not followed up: *easing off:
the last 2 answers were also weak*.

---

## 6. How it connects to the Day 33 state

The engine adds one section, `state["adaptive"]`, to the Day 33 interview state
and writes each follow-up into the same `follow_ups` list of the response, with
two extra fields (`trigger` and `difficulty`). The framework note shows the
fields. Replies are read with the same readable-answer check as every other
answer, and the first answer is never overwritten.

---

## 7. Honest gaps

- **The tree reads wording, not meaning.** A long answer with a number in it can
  read as confident while saying very little, and a short exact answer reads as
  simple. Every branch can be explained, but none of it has been checked against
  real interviews.
- **Prompts are fixed.** The tree chooses which of four sentences to ask for a
  question. It does not build on the candidate's own words. PRD Phase 15 and 39
  describe follow-ups generated from the answer; that is not built.
- **Limits are starting values**: 2 per question, 6 per interview, easing off after
  2 weak answers, the same trigger at most twice in a row.
- **Easing off means a candidate who keeps answering vaguely is probed less.**
  That is a choice not to press. The weak answers are still stored.
- **A bad line or silence is recorded but not re-asked.** The screening call's retry
  logic is not wired in. A candidate who asks "what do you mean?" is read as a
  short answer.
- **No scoring, voice or video** (PRD Phase 11 to 14, 16, 17, 20), and English only.
- **Never tried on a person.** The prompts and the 8 and 25 word limits were written
  and tested by the developer with hand-written answers.
  