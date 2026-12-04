# Adaptive Questioning Framework (Day 34)

How the HR interview adapts its follow-ups to the candidate's answers: what the
pieces are, what the interview remembers so it does not repeat itself, and what
can be changed. The order of the checks is drawn in `FOLLOW_UP_DECISION_TREE.md`.
The questions and the interview state it builds on are in
`HR_QUESTION_BANK_ARCHITECTURE.md` and `HR_INTERVIEW_FLOW_DESIGN.md` (Day 33).

Code: `interview_ai/hr_answer_analysis.py`, `interview_ai/hr_follow_up_prompts.py`,
`interview_ai/hr_follow_up_engine.py`. Tests: `tests/test_hr_follow_up.py`.

PRD anchor: Phase 15 (AI HR Interview Question Engine: dynamic follow-up
questions, adaptive questioning based on responses). Phase 39 is the technical
round version, built on a later day.

**What this is not.** Nothing asks, listens or speaks, and nothing is scored. The
framework chooses which follow-up to ask from how an answer reads. The follow-up
sentences are fixed; they are not written from the candidate's words.

---

## 1. The brief against what was built

| Brief (Day 34) | Built | Where |
|---|---|---|
| Detect incomplete or vague answers | Six readings of an answer: none, incomplete, vague, no example, simple, confident | `hr_answer_analysis.py` |
| Trigger: clarification | `clarification` | `hr_follow_up_prompts.py` |
| Trigger: deepening questions | `deepening` | `hr_follow_up_prompts.py` |
| Trigger: example-based prompts | `example` | `hr_follow_up_prompts.py` |
| Simple responses lead to a deeper probe | A simple answer gets the deepening prompt | `TRIGGER_ORDER` in the engine |
| Confident responses lead to a scenario-based follow-up | A fourth trigger, `scenario` | `hr_follow_up_prompts.py` |
| Prevent repetitive questioning | Four no-repeat rules | `decide_follow_up()` |
| Add conversation state tracking | `state["adaptive"]` | `start_adaptive_tracking()` |
| Deliverable: follow-up engine module | `ask_follow_up()`, `record_follow_up_reply()` | `hr_follow_up_engine.py` |
| Deliverable: adaptive questioning framework | This note | |
| Deliverable: decision tree logic | `decide_follow_up()` and its diagram | `FOLLOW_UP_DECISION_TREE.md` |

---

## 2. The four pieces

```
 answer text
     |
     v
 hr_answer_analysis    reads the answer: incomplete / vague / no example / simple / confident
     |
     v
 hr_follow_up_engine   gates, picks a trigger, applies the no-repeat rules, records the decision
     |
     v
 hr_follow_up_prompts  the sentence for this question slot and trigger
     |
     v
 the interview state   the follow-up is stored, waiting for its reply; the reply is read the same way
```

**Reading the answer.** Small, plain rules, so every label has a reason. It reuses
the vague-phrase list from Day 25 and the hedge and filler measures from Day 27,
so the project has one idea of "vague". The word limits are 8 (under that is
incomplete) and 25 (at or over that, with concrete detail, can be confident).

**Triggers and prompts.** Four triggers, one prompt for each of the 8 question slots
that take a follow-up, 32 prompts in all. No two are the same sentence. The
introduction and the two availability questions take no follow-up, as in Day 33.

**The engine.** `ask_follow_up(state, question)` is what a voice layer would call after each
answer. It returns the decision, and if the decision is to ask, the sentence to
say. `record_follow_up_reply(state, question, text)` stores the reply. Nothing
else is needed to run an interview's follow-ups.

**State.** Plain data in the Day 33 interview dict, below.

---

## 3. Difficulty adaptation

The difficulty follows the answer, one step at a time:

| The answer showed | The follow-up | Difficulty |
|---|---|---|
| It was too short or vague | Ask them to say it more clearly | easier |
| It was clear but had nothing concrete | Ask for a real example | same level |
| It was concrete but light | Probe: why, what came of it, what was learned | deeper |
| It was long, concrete and sure | A what-if that stretches it | harder |

Because the reply to a follow-up is read the same way as the first answer, the
difficulty can move during one question. A vague answer gets a clarification; if
the reply is clear and concrete, the second follow-up is a scenario, not another
clarification. The tree shows the loop.

The other direction is also handled. After two weak first answers in a row the
engine stops pressing ("easing off") and lets the interview move on. Questions
that take no follow-up are not counted.

---

## 4. Conversation state tracking

`start_adaptive_tracking(state)` adds one section to the Day 33 state. Everything
is plain data and survives a trip through JSON.

| Field | What it holds |
|---|---|
| `limits` | The four limits (below) |
| `used_prompts` | Every follow-up sentence asked so far in this interview |
| `questions[id].first_quality` | How the first answer to each question read (only for questions that take follow-ups) |
| `questions[id].triggers_used` | Which triggers have been asked on each question |
| `decisions` | Every decision, asked or not, with the reason in plain words |

Real output after the vague-answer example (the engine's own state):

```json
{
  "used_prompts": [
    "I want to be sure I follow. Could you walk me through that again, step by step?",
    "Suppose you joined a team that works very differently from what you are used to. How would you settle in?"
  ],
  "questions": {
    "hr_sde_ii_career_journey_01": {
      "first_quality": "vague",
      "triggers_used": ["clarification", "scenario"]
    }
  }
}
```

Each follow-up is also written into the response's `follow_ups` list, next to the
first answer, with its `trigger` and `difficulty`, and its reply is added to the
same entry (`raw_text`, `normalized_text`, `status`, `word_count`). The candidate's
words are never changed. A reply that is silent or unreadable is recorded as
such and ends the probing on that question.

`summarize_follow_ups(state)` gives the counts: how many follow-ups of each kind
were asked, and how many decisions ended in "nothing to ask".

---

## 5. Preventing repetition

Four rules, each with its own test, and the reason is in the decision log:

1. A trigger is used at most once on a question.
2. "Example" is not asked when the candidate already gave one.
3. A sentence already asked in the interview is never asked again.
4. The same trigger is not used on more than 2 follow-ups in a row.

Two limits sit beside them: 2 follow-ups on any question and 6 in the whole
interview. All the limits are in `ADAPTIVE_LIMITS` and can be set per interview:

| Limit | Default |
|---|---|
| `follow_ups_per_question` | 2 |
| `follow_ups_per_interview` | 6 |
| `ease_off_after_weak_answers` | 2 |
| `same_trigger_in_a_row` | 2 |

---

## 6. How it sits with Day 33

Day 33 has a simpler rule: one fixed prompt per question, asked when the answer
is under 20 words (`follow_up_eligibility` and `start_follow_up`). That code is
unchanged and still works. The Day 34 engine is the adaptive version; a caller uses
one or the other. Both write into the same state and count into the same
`follow_ups_used`. The Day 34 engine does not use the 20 word rule, because a
long, confident answer is exactly the one that gets a scenario.

---

## 7. How to change it

| To do this | Change |
|---|---|
| Reword a follow-up | Edit its sentence in `FOLLOW_UP_PROMPTS` (`hr_follow_up_prompts.py`) |
| Give a new question slot follow-ups | Add its four prompts there; a test checks the prompts match the slots that take a follow-up |
| Change which trigger fits which answer | `TRIGGER_ORDER` in `hr_follow_up_engine.py` |
| Change what counts as short, vague or confident | `MIN_ANSWER_WORDS`, `CONFIDENT_ANSWER_WORDS` and the word lists in `hr_answer_analysis.py` |
| Change the limits | `ADAPTIVE_LIMITS`, or pass `limits=` to `start_adaptive_tracking` |

---

## 8. Honest gaps

- **Adaptive in which follow-up, not in writing one.** The engine picks from 4
  fixed sentences per question. It never uses the candidate's own words. That second
  step (PRD Phase 15 and 39) needs real language understanding and is not built.
- **It reads wording, not meaning.** "Has an example" means a number or a phrase
  like "I built". A long answer that says nothing can read as confident, and
  a short exact one as simple. The word limits are 8 and 25, and have not
  been tried on real interviews.
- **Easing off trades depth for comfort.** A candidate who keeps answering
  vaguely is probed less. The weak answers are still stored for the recruiter.
- **A bad line or silence is not recovered.** It is recorded, and nothing re-asks.
  The screening call's retry logic is not wired in.
  A candidate asking "what do you mean?" is read as a short answer.
- **Scenarios are general**, not tailored to the role. Situational judgement as an
  assessment is PRD Phase 17, later.
- **Never tried on a person.** The prompts and limits were written and tested by the
  developer with hand-written answers.
- **No scoring, voice or video** (PRD Phase 11 to 14, 16, 17, 20), and English only.