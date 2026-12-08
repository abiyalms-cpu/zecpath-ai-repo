"""
Day 35 -- the communication score (0 to 100) for the HR interview.

communication_metrics.py measures; this file turns the measurements into one
score. The formula is one line:

    score = sum(weight x sub-score) / sum(weight)     over the sub-scores that could be judged

Six dimensions, each scored 0-100:

    fluency 25   clarity 25   fillers 15   structure 15   grammar 10   vocabulary 10

A dimension that cannot be judged (for example structure, when no answer was
long enough to have one) is left out and the other weights are scaled up to make
100. It is never counted as zero and never guessed.

Before anything is scored there is an evidence gate: under 60 words of speech
gives no score at all, and under 150 words gives a score marked low reliability.

The input is plain text only. No name, id, gender, resume or job is read, so two
candidates who say the same words get the same score. The formula, the bands and
the safeguards are written up in COMMUNICATION_SCORING_FORMULA.md.
"""

from interview_ai.communication_metrics import (
    LONG_ANSWER_WORDS, measure_clarity, measure_fillers, measure_fluency, measure_grammar,
    measure_structure, measure_vocabulary, words_of, _normalized,
)

# Starting values written by the developer, not fitted to real interviews.
WEIGHTS = {"fluency": 25, "clarity": 25, "fillers": 15, "structure": 15, "grammar": 10, "vocabulary": 10}

MIN_WORDS_TO_SCORE = 60      # under this: no score
RELIABLE_WORDS = 150         # from this: reliability "ok", below it "low"
STRONG_FROM = 80
ADEQUATE_FROM = 60

# What this score does not look at, returned with every result.
NOT_MEASURED = ["speech pace", "tone of voice", "pronunciation and accent",
                "confidence level", "response relevance"]

# The seven things done to keep the score fair, in words. Each is tested.
BIAS_SAFEGUARDS = [
    "Every measure is a rate per 100 words or a share of answers, never a raw count.",
    "Under 60 words of speech there is no score, instead of a low one.",
    "Grammar and vocabulary carry the lowest weights (10 each).",
    "Constructions that are normal in Indian English (\"I am having\", \"discuss about\", "
    "\"since three years\", \"myself\", \"revert back\", \"do the needful\") are not counted as errors.",
    "\"like\", \"so\", \"actually\" and \"basically\" count as fillers only when set off by commas.",
    "Answers under 25 words are not judged on clarity or structure.",
    "Only the answer text is read: no name, id, gender, resume or job.",
]


def _scale(value, zero_at, full_at):
    """A straight line from 0 (at `zero_at`) to 100 (at `full_at`), clipped.
    Works whether `full_at` is above or below `zero_at`."""
    fraction = (value - zero_at) / (full_at - zero_at)
    return round(max(0.0, min(1.0, fraction)) * 100, 1)


def _plural(n, word):
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


# ---------- one function per dimension: (score, details, reasons) ----------

def _fillers(answers):
    d = measure_fillers(answers)
    if not d["word_count"]:
        return None, d, ["no words to count fillers in"]
    score = _scale(d["rate_per_100"], 10, 1)
    if d["count"] == 0:
        return score, d, ["no filler words found"]
    which = ", ".join(f"{w} x{n}" for w, n in sorted(d["by_word"].items()))
    return score, d, [f"{d['count']} filler words in {d['word_count']} words "
                      f"({d['rate_per_100']} per 100): {which}"]


def _fluency(answers):
    d = measure_fluency(answers)
    if not d["word_count"]:
        return None, d, ["no words to judge"]
    score = 100 - 10 * d["repeat_rate"] - 8 * d["restart_rate"] - 50 * (d["fragment_share"] or 0)
    score = round(max(0.0, score), 1)
    reasons = []
    if d["repeats"]:
        reasons.append(f"{_plural(d['repeats'], 'repeated word')} ({d['repeat_rate']} per 100)")
    if d["restarts"]:
        reasons.append(f"{_plural(d['restarts'], 'restart')} such as \"I mean\" ({d['restart_rate']} per 100)")
    if d["fragments"]:
        reasons.append(f"{d['fragments']} of {d['sentences_checked']} sentences were broken off")
    if not reasons:
        reasons.append("no repeated words, restarts or broken-off sentences found")
    return score, d, ["; ".join(reasons)]


def _grammar(answers):
    d = measure_grammar(answers)
    if not d["word_count"]:
        return None, d, ["no words to judge"]
    score = _scale(d["rate_per_100"], 6, 0)
    if d["errors"] == 0:
        return score, d, ["no clear grammar errors found (the check is small, see the gaps)"]
    shown = ", ".join(f"\"{e}\"" for e in d["examples"])
    return score, d, [f"{_plural(d['errors'], 'clear grammar error')} in {d['word_count']} words "
                      f"({d['rate_per_100']} per 100), such as {shown}"]


def _vocabulary(answers):
    d = measure_vocabulary(answers)
    if d["mattr"] is None:
        return None, d, [f"only {d['word_count']} words, at least 40 needed to judge the range of words"]
    score = _scale(d["mattr"], 0.55, 0.85)
    return score, d, [f"{d['distinct_words']} different words in {d['word_count']}; MATTR {d['mattr']}"]


def _clarity(answers):
    d = measure_clarity(answers)
    parts = [d["explains"], d["detail"], d["sentences"], d["directness"]]
    parts = [p for p in parts if p is not None]
    if not parts:
        return None, d, ["nothing to judge clarity on"]
    score = round(sum(parts) / len(parts), 1)
    reasons = []
    if d["long_answers"]:
        n = d["long_answers"]
        reasons.append(f"{d['explains']:.0f}% of {n} long answers said why or how")
        reasons.append(f"{d['detail']:.0f}% gave something concrete")
    if d["mean_sentence_words"] is not None:
        reasons.append(f"sentences averaged {d['mean_sentence_words']} words")
    if d["unclear_phrases"]:
        reasons.append(f"{_plural(d['unclear_phrases'], 'unclear phrase')} such as \"not sure\"")
    return score, d, ["; ".join(reasons)]


def _structure(answers):
    d = measure_structure(answers)
    if d["score"] is None:
        return None, d, [f"no answer was long enough ({LONG_ANSWER_WORDS} words) to judge its structure"]
    n = d["answers_judged"]
    return d["score"], d, [f"of {n} long answers: {d['with_support']} gave support, "
                           f"{d['with_sequence']} used a sequence or contrast, "
                           f"{d['with_outcome']} said how it ended"]


_DIMENSIONS = {
    "fluency": _fluency, "clarity": _clarity, "fillers": _fillers,
    "structure": _structure, "grammar": _grammar, "vocabulary": _vocabulary,
}


def _label(score):
    if score >= STRONG_FROM:
        return "strong"
    if score >= ADEQUATE_FROM:
        return "adequate"
    return "needs_work"


# ---------- the score ----------

def score_communication(answers):
    """Scores a list of answers, each a dict with "raw_text" and
    "normalized_text". The answers are not changed. Returns:

        score         0-100 whole number, or None (reason says why)
        label         "strong" / "adequate" / "needs_work", or None
        reliability   "ok" (150+ words), "low" (60-149), or None
        reason        why there is no score, else None
        dimensions    each dimension's score, weight, effective_weight, details, reasons
        evidence      how many answers and words were scored
        not_measured  what this score does not cover
    """
    answers = [a for a in answers if isinstance(a, dict)]
    words = sum(len(words_of(_normalized(a))) for a in answers)
    evidence = {"answers_scored": len(answers), "words_scored": words}

    if words < MIN_WORDS_TO_SCORE:
        return {"score": None, "label": None, "reliability": None,
                "reason": f"not enough speech to judge fairly: {words} words, at least "
                          f"{MIN_WORDS_TO_SCORE} needed",
                "dimensions": {}, "evidence": evidence, "not_measured": list(NOT_MEASURED)}

    dimensions = {}
    for name, measure in _DIMENSIONS.items():
        sub_score, details, reasons = measure(answers)
        dimensions[name] = {"score": sub_score, "weight": WEIGHTS[name], "effective_weight": 0.0,
                            "used": sub_score is not None, "details": details, "reasons": reasons}

    used = [d for d in dimensions.values() if d["used"]]
    total_weight = sum(d["weight"] for d in used)
    for d in used:
        d["effective_weight"] = round(d["weight"] * 100 / total_weight, 1)
    score = round(sum(d["weight"] * d["score"] for d in used) / total_weight)

    return {"score": score, "label": _label(score),
            "reliability": "ok" if words >= RELIABLE_WORDS else "low",
            "reason": None, "dimensions": dimensions, "evidence": evidence,
            "not_measured": list(NOT_MEASURED)}


# ---------- reading answers from a Day 33 interview ----------

def _readable(entry):
    """True for an answer or follow-up reply that holds readable text. A Day 34
    reply carries a status; a Day 33 reply has only raw_text."""
    if not isinstance(entry, dict) or not isinstance(entry.get("raw_text"), str):
        return False
    if "status" in entry and entry["status"] != "answered":
        return False
    return bool(entry.get("raw_text", "").strip())


def answers_from_interview_state(state, questions):
    """The free-text answers and follow-up replies of an interview, question by
    question. Silence and unreadable answers are left out, and so are duration
    answers ("two months"): those are facts, not speech."""
    by_id = {q["id"]: q for q in questions}
    answers = []
    for question_id in state["question_ids"]:
        response = state["responses"].get(question_id)
        question = by_id.get(question_id)
        if response is None or question is None:
            continue
        if question["expected_answer_type"] != "free_text":
            continue
        if response["status"] == "answered":
            answers.append({"raw_text": response["raw_text"],
                            "normalized_text": response["normalized_text"]})
        for reply in response.get("follow_ups", []):
            if _readable(reply):
                answers.append({"raw_text": reply["raw_text"],
                                "normalized_text": reply.get("normalized_text") or reply["raw_text"]})
    return answers


def score_interview(state, questions):
    """The communication score for a Day 33 interview state."""
    return score_communication(answers_from_interview_state(state, questions))


# ---------- Honest gaps ----------
#
# - Every number here (weights, bands, 60 and 150 words, the label lines) is a
#   starting value written by the developer. Nothing was fitted to real
#   interviews, and the label lines moved once after the first sample run.
# - "Normalize scoring to reduce bias" is done by the seven safeguards. They exist
#   and are tested; that does not show the score is unbiased, which needs real
#   interview data this repo does not have.
# - Four of the six dimensions give clean text 100, so the spread between a good
#   and an average candidate comes mostly from clarity and structure. The score
#   separates clearly poor from fine better than it ranks good candidates.
# - It reads the transcript, with the speech recognizer's mistakes, punctuation and
#   any filler words it removed. Text rules cannot correct that.
# - Text only: no pace, tone, pronunciation, accent, confidence or relevance.
# - It is one input to the later decision engine (PRD Phase 20), not a decision.
# - English only.