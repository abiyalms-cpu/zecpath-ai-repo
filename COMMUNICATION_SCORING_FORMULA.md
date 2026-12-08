# Communication Score: Model and Formula (Day 35)

How the HR interview's communication score (0 to 100) is worked out, what it
measures, and how it is kept fair. The code is in
`interview_ai/communication_metrics.py` (the measurements) and
`interview_ai/communication_score.py` (the formula). Real outputs are in
`COMMUNICATION_SCORE_SAMPLES.md`, produced by `communication_demo.py`. Tests:
`tests/test_communication_score.py`.

PRD anchors: Phase 16 (Communication Skills Analysis: fluency and clarity,
grammar and vocabulary, a communication skill score from 0 to 100), Phase 20
(the score is one input to the decision engine) and Phase 2 (bias-reduced scoring).

**What this is not.** It is a text score. There is no audio in this repo, so
speech pace, tone of voice and pronunciation are not measured. It is not a hiring
decision, and it has not been tried on real interviews. Phase 16 also lists
confidence level and response relevance; those are not in this score either.

---

## 1. The brief against what was built

| Brief (Day 35) | Built |
|---|---|
| Fluency (sentence continuity) | `fluency`: repeated words, restarts, broken-off sentences |
| Grammar quality | `grammar`: three rules for clear errors, not a full grammar checker |
| Vocabulary range | `vocabulary`: MATTR, a measure that is fair to short and long answers |
| Clarity of explanation | `clarity`: does it say why or how, give detail, stay direct, use sensible sentences |
| Detect filler words | `fillers`: counted and listed by word |
| Measure answer structure | `structure`: support, sequence, outcome |
| Communication score 0 to 100 | `score_communication()`: the weighted average below |
| Normalize scoring to reduce bias | Seven safeguards (section 4), each with a test |
| Deliverable: scoring model | The two modules |
| Deliverable: formula documentation | This note |
| Deliverable: sample outputs | `COMMUNICATION_SCORE_SAMPLES.md` |

---

## 2. The formula

```
score = sum(weight x sub-score) / sum(weight)     over the sub-scores that could be judged
```

Each sub-score is 0 to 100. The score is rounded to a whole number.

| Dimension | Weight | Sub-score |
|---|---|---|
| `fluency` | 25 | 100 - 10 x repeated words per 100 words - 8 x restarts per 100 words - 50 x share of broken-off sentences (not below 0) |
| `clarity` | 25 | The average of the parts that could be judged: **explains**, **detail**, **sentences**, **directness** (below) |
| `fillers` | 15 | 100 at 1 filler per 100 words or fewer, 0 at 10 or more, a straight line between |
| `structure` | 15 | The average over long answers of 40 (support) + 20 (sequence) + 40 (outcome) |
| `grammar` | 10 | 100 with no clear errors, 0 at 6 or more per 100 words, a straight line between |
| `vocabulary` | 10 | 0 at MATTR 0.55 or lower, 100 at 0.85 or higher, a straight line between |

**A part that cannot be judged is left out, and the other weights are scaled up
to make 100.** It is not set to zero and it is not guessed. The result shows each
dimension's `effective_weight` so the scaling is visible.

### What each measure counts

- **Fillers.** "um", "umm", "uh", "uhh", "erm", "hmm", "you know" always count.
  "like", "so", "actually" and "basically" count only when set off by commas ("I
  was, like, building an app"). "I like Python" and "so that we could" do not.
- **Fluency.** A word said twice in a row ("I I went"), except "had had" and "that
  that". Restart phrases such as "I mean", "sorry", "no wait". Sentences under 3
  words, counted only in an answer that has 3 or more sentences.
- **Grammar.** Three rules: a wrong form of be or have for the subject ("they
  was", "he have"), the past tense after "did not" ("didn't went"), and "more
  better". Correct inversions such as "would he have gone" are not flagged.
- **Vocabulary.** MATTR (moving-average type-token ratio, 20-word window): the
  share of different words in each window, averaged. Unlike a plain type-token
  ratio it does not fall just because the candidate said more. Not judged under 40 words.
- **Clarity**, for long answers (25 words or more), four parts:
  - *explains*: the share that say why or how ("because", "so that", "as a result"...)
  - *detail*: the share with something concrete (a number, "I built...", "for example"; the Day 34 check)
  - *sentences*: 100 for an average of 8 to 25 words a sentence, falling to 0 at 4 and at 45; not judged when the text has no punctuation
  - *directness*: 100 minus 25 for every "not sure / it depends / no idea" phrase per 100 words
- **Structure**, for long answers only: 40 points if it has support (an example, a
  number or a reason), 20 for a sequence or contrast word ("first", "then",
  "but"), 40 for saying how it ended ("as a result", "learned", "finally"...).

### Worked examples (real, from the samples)

Sample 3 (all six dimensions judged): `(25 x 100 + 25 x 56.9 + 15 x 62.4 + 15 x 40 + 10 x 100 + 10 x 100) / 100`
= 74.6, shown as **75**.

Sample 4 (structure not judged, because no answer was 25 words long): the weights
used are 25 + 25 + 15 + 10 + 10 = 85, so `(25 x 57.6 + 25 x 26.2 + 15 x 0 + 10 x 100 + 10 x 100) / 85`
= 48.2, shown as **48**. Fluency's effective weight is 29.4, not 25.

---

## 3. When there is no score, and how much to trust one

| Words of speech (filler words not counted) | Result |
|---|---|
| Under 60 | **No score**, and the reason: "not enough speech to judge fairly" |
| 60 to 149 | A score with reliability `low` |
| 150 or more | A score with reliability `ok` |

The label is a plain description of the number, not a decision: **strong** from
80, **adequate** from 60, **needs_work** below 60.

---

## 4. How the score is kept fair

"Normalize scoring to reduce bias" is done in seven ways. Each is in the code and
has a test. Number 7 is also checked by a search of the source code for the
candidate id and job id.

| # | Safeguard | Why |
|---|---|---|
| 1 | Every measure is a rate per 100 words or a share of answers, never a raw count | A long answer is not rewarded for being long, and a short one is not punished |
| 2 | Under 60 words there is no score instead of a low one | Too little speech is not evidence of poor communication |
| 3 | Grammar and vocabulary carry the lowest weights (10 each); clarity and structure carry 40 | Grammar and vocabulary are the measures most tied to a speaker's variety of English; how well the answer is organized matters more for the job |
| 4 | Constructions that are normal in Indian English ("I am having", "discuss about", "since three years", "myself Rahul", "revert back", "do the needful") are not counted as errors | They are understood without effort, and marking them would score the dialect, not the clarity |
| 5 | "like" and "so" are fillers only when set off by commas | Otherwise ordinary words in ordinary sentences are counted against the candidate |
| 6 | Answers under 25 words are not judged on clarity or structure | "Two months" is a complete answer |
| 7 | Only the answer text is read: no name, id, gender, resume or job | A test checks the scoring code never refers to the candidate id or job id, and that two different candidates with the same words get the same score |

Sample 2 in the samples note is Sample 1 with three sentences rewritten in these
phrasings. It gets exactly the same score (89).

---

## 5. Where the answers come from

`score_interview(state, questions)` reads a Day 33 interview state. It scores the
candidate's readable free-text answers and their readable follow-up replies (Day
34), question by question. It leaves out:

- silent and unreadable answers (they are recorded, not scored),
- "how soon could you join" (a duration, a fact and not communication).

`score_communication(answers)` takes any list of `{"raw_text", "normalized_text"}`.
The candidate's words are never changed.

---

## 6. How to change it

| To do this | Change |
|---|---|
| Change a weight | `WEIGHTS` in `communication_score.py` (the tests pin the current values, so they will tell you what else to update) |
| Change a band (what counts as 0 or 100) | The `_scale(...)` call for that dimension in `communication_score.py` |
| Change the minimum speech, the reliable amount, the label lines | `MIN_WORDS_TO_SCORE`, `RELIABLE_WORDS`, `STRONG_FROM`, `ADEQUATE_FROM` |
| Add a grammar rule | `GRAMMAR_RULES` in `communication_metrics.py`; add the phrase to the tests and check it is an error in every major variety of English |
| Add a filler word | `STRICT_FILLERS`, or `AMBIGUOUS_FILLERS` if it is also an ordinary word |

---

## 7. Honest gaps

- **Not fitted to anything.** The weights, bands and limits were written by the
  developer. The label lines were moved once, from 75 and 50 to 80 and 60, after the
  first sample run put the average sample on the "strong" line. None of this is
  tuned on real interviews, and nobody has been interviewed with it.
- **"Reduces bias" means the safeguards exist and are tested.** It does not mean the
  score has been shown to be unbiased: there is no real interview data to measure
  that, and what counts as a tolerated construction is a judgement by one person.
- **Four of the six dimensions are easy to max out.** Fluency, fillers, grammar and
  vocabulary give a clean answer 100, so a candidate with clean but thin answers
  starts with about half the points, and the difference between candidates comes
  mostly from clarity and structure. The score is better at separating clearly poor
  from fine than at ranking good candidates.
- **The recognizer is outside this score.** It sees the words the speech
  recognizer returned, with its mistakes and punctuation. A recognizer that handles some
  accents worse gives those candidates a worse transcript, and a recognizer that
  strips filler words makes every candidate look filler-free. Text rules cannot fix that.
- **The grammar check is three rules.** It misses most errors and separates
  candidates very little, which is why it weighs 10.
- **Word patterns are not understanding.** "Has a reason", "has an example" and "said
  how it ended" are word lists. A long answer that says nothing but has "because" and
  a number in it scores well on structure.
- **Text only.** No pace, tone, pronunciation or accent (PRD Phase 16 lists pace and
  tone; they need audio), and no confidence level or relevance.
- **Day 27 is separate.** The screening report's `communication_strength` label
  (Day 27) is unchanged. It counts "like" and "so" as fillers everywhere, which is
  why the Day 35 filler count is stricter.
- **English only.**