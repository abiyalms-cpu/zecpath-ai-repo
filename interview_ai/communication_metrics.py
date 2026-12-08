"""
Day 35 -- measuring how an answer is communicated (text only).

This module takes the candidate's answers as text and measures six things.
It only measures; turning the measurements into a 0-100 score is
communication_score.py's job.

    fillers      filler words per 100 words ("um", "uh", "you know", ...)
    fluency      sentence continuity: repeated words, restarts, broken-off sentences
    grammar      a few clear grammar errors per 100 words
    vocabulary   range of words used (MATTR, a length-fair measure)
    clarity      does the answer explain, give detail, stay direct, use sensible sentences
    structure    does a longer answer make a point, support it and say how it ended

Every measure takes `answers`, a list of dicts with "raw_text" (what the speech
recognizer returned) and "normalized_text" (the same with filler words removed,
from the Day 24 cleanup). That is the shape of an answer in the Day 33
interview state, so these functions work on it directly.

Two choices that matter for fairness, kept here so they are in one place:

- Everything that depends on how much was said is a RATE per 100 words, or a
  share of answers, never a raw count. A long answer is not rewarded for being
  long and a short one is not punished for being short.
- Where a measure cannot be judged from the text (no punctuation to split
  sentences on, too few words for the vocabulary measure, no answer long enough
  to have a structure) it returns None for that part. It is left out of the
  score; it is never filled in with a guess.

Text only: there is no audio in this repo, so speech pace, tone and
pronunciation are not measured (see the honest-gaps block at the bottom).
"""

import re

from interview_ai.hr_answer_analysis import analyze_answer

# ---------- shared helpers ----------

_WORD_PATTERN = re.compile(r"[a-z0-9']+")
_SENTENCE_END = re.compile(r"[.!?]+")

# An answer has to be at least this long to be judged for clarity and structure.
# Shorter answers ("Two months", "Yes, I can relocate") are complete as they are.
LONG_ANSWER_WORDS = 25


def words_of(text):
    """Lowercase words (letters, digits, apostrophes). None or "" gives []."""
    return _WORD_PATTERN.findall(text.lower()) if isinstance(text, str) else []


def _text_of(answer, key):
    value = answer.get(key)
    return value if isinstance(value, str) else ""


def _raw(answer):
    return _text_of(answer, "raw_text") or _text_of(answer, "normalized_text")


def _normalized(answer):
    return _text_of(answer, "normalized_text") or _text_of(answer, "raw_text")


def split_sentences(text):
    """The sentences of a text, or None when it has no sentence-ending
    punctuation at all (speech recognition often returns one long run). A
    missing full stop says nothing about how the candidate spoke, so such a text
    is not judged by its sentences."""
    if not isinstance(text, str) or not _SENTENCE_END.search(text):
        return None
    parts = [p.strip() for p in _SENTENCE_END.split(text)]
    return [p for p in parts if p]


def _rate(count, word_count):
    return round(count * 100 / word_count, 2) if word_count else 0.0


# ---------- fillers ----------

# Always a filler.
STRICT_FILLERS = ["um", "umm", "uh", "uhh", "erm", "hmm", "hmmm", "you know"]

# Real words that are only a filler when they are set off with a comma
# ("I was, like, building an app"). "I like Python" and "so that we could" are
# ordinary speech and are not counted. (Day 27's hesitation count treats these
# four as fillers everywhere; that is too blunt for a score.)
AMBIGUOUS_FILLERS = ["like", "so", "actually", "basically"]

_STRICT_PATTERN = re.compile(r"\b(" + "|".join(re.escape(w) for w in STRICT_FILLERS) + r")\b")
_AMBIGUOUS = "|".join(AMBIGUOUS_FILLERS)
_AMBIGUOUS_PATTERN = re.compile(r",\s*(" + _AMBIGUOUS + r")\b|\b(" + _AMBIGUOUS + r")(?=\s*,)")


def count_fillers(raw_text):
    """{word: count} for the filler words in one raw answer."""
    lowered = raw_text.lower() if isinstance(raw_text, str) else ""
    counts = {}
    for match in _STRICT_PATTERN.finditer(lowered):
        counts[match.group(1)] = counts.get(match.group(1), 0) + 1
    for match in _AMBIGUOUS_PATTERN.finditer(lowered):
        word = match.group(1) or match.group(2)
        counts[word] = counts.get(word, 0) + 1
    return counts


def measure_fillers(answers):
    """Filler words per 100 words, over the raw text of all the answers."""
    by_word = {}
    word_count = 0
    for answer in answers:
        raw = _raw(answer)
        word_count += len(words_of(raw))
        for word, n in count_fillers(raw).items():
            by_word[word] = by_word.get(word, 0) + n
    count = sum(by_word.values())
    return {"count": count, "by_word": by_word, "word_count": word_count,
            "rate_per_100": _rate(count, word_count)}


# ---------- fluency ----------

# Said again on purpose or correctly ("had had", "that that").
_ALLOWED_REPEATS = {"had", "that"}
_REPEAT_PATTERN = re.compile(r"\b([a-z']+)[,\s]+\1\b")

_RESTART_PHRASES = [
    "i mean", "sorry", "no wait", "let me rephrase", "what i meant", "or rather",
    "let me start again", "let me say that again",
]


def count_repeats(raw_text):
    """Immediate word repetitions ("I I went", "the the project")."""
    lowered = raw_text.lower() if isinstance(raw_text, str) else ""
    fillers = set(STRICT_FILLERS)
    return sum(1 for m in _REPEAT_PATTERN.finditer(lowered)
               if m.group(1) not in _ALLOWED_REPEATS and m.group(1) not in fillers)


def count_restarts(raw_text):
    lowered = raw_text.lower() if isinstance(raw_text, str) else ""
    return sum(lowered.count(phrase) for phrase in _RESTART_PHRASES)


def measure_fluency(answers):
    """Sentence continuity. Counts repeated words and restarts per 100 words,
    and the share of broken-off sentences (under 3 words) in answers that have
    3 or more sentences. `fragment_share` is None when no answer had enough
    punctuation to check."""
    repeats = restarts = word_count = 0
    fragments = sentences_checked = 0
    for answer in answers:
        raw = _raw(answer)
        word_count += len(words_of(raw))
        repeats += count_repeats(raw)
        restarts += count_restarts(raw)
        sentences = split_sentences(raw)
        if sentences and len(sentences) >= 3:
            sentences_checked += len(sentences)
            fragments += sum(1 for s in sentences if len(words_of(s)) < 3)
    return {
        "repeats": repeats, "restarts": restarts, "word_count": word_count,
        "repeat_rate": _rate(repeats, word_count),
        "restart_rate": _rate(restarts, word_count),
        "fragments": fragments, "sentences_checked": sentences_checked,
        "fragment_share": round(fragments / sentences_checked, 3) if sentences_checked else None,
    }


# ---------- grammar ----------
#
# A deliberately short list of errors that are errors in every major variety of
# English and that a listener would notice. It is not a grammar checker and it
# catches only a fraction of real errors. It does NOT flag constructions that are
# normal in Indian English and are understood without effort (TOLERATED below);
# marking those as errors would score the variety of English, not the clarity.

_INVERSION_GUARD = (
    r"(?<!would )(?<!could )(?<!should )(?<!might )(?<!must )(?<!will )"
    r"(?<!can )(?<!may )(?<!did )(?<!does )(?<!do )"
)

GRAMMAR_RULES = [
    ("wrong form of 'be' or 'have' for the subject", re.compile(
        r"\b(?:(?:i|you|we|they) is|(?:he|she|it) are|(?:he|she|it|we|they|you) am|"
        r"(?:we|they|you) was|(?:i|we|they|you) has)\b"
        r"|" + _INVERSION_GUARD + r"\b(?:he|she|it) have\b")),
    ("past tense after 'did not' / 'do not'", re.compile(
        r"\b(?:didn't|did not|doesn't|does not|don't|do not|can't|cannot|couldn't|won't|wouldn't|shouldn't) "
        r"(?:went|saw|took|made|came|gave|knew|ate|wrote|had|did|found|told|thought|felt)\b")),
    ("'more' or 'most' with a comparative", re.compile(
        r"\b(?:more|most) (?:better|easier|faster|bigger|smaller|higher|lower|simpler|best|worse)\b")),
]

# Phrases the check leaves alone on purpose.
TOLERATED = ["i am having", "discuss about", "since three years", "myself", "revert back",
             "do the needful", "prepone", "cousin brother"]


def find_grammar_errors(text):
    """[(rule, matched text)] for the clear errors in one answer."""
    lowered = text.lower() if isinstance(text, str) else ""
    return [(name, m.group(0)) for name, pattern in GRAMMAR_RULES for m in pattern.finditer(lowered)]


def measure_grammar(answers):
    errors = []
    word_count = 0
    for answer in answers:
        text = _normalized(answer)
        word_count += len(words_of(text))
        errors.extend(find_grammar_errors(text))
    return {"errors": len(errors), "examples": [e[1] for e in errors[:3]],
            "word_count": word_count, "rate_per_100": _rate(len(errors), word_count)}


# ---------- vocabulary ----------

MATTR_WINDOW = 20
MIN_VOCAB_WORDS = 40


def mattr(tokens, window=MATTR_WINDOW):
    """Moving-average type-token ratio: the share of different words in every
    window of `window` words, averaged. Unlike a plain type-token ratio it does
    not fall just because the speaker said more, so a short and a long interview
    are compared fairly. None when there are fewer than `window` words."""
    if len(tokens) < window:
        return None
    ratios = [len(set(tokens[i:i + window])) / window for i in range(len(tokens) - window + 1)]
    return sum(ratios) / len(ratios)


def measure_vocabulary(answers):
    """Range of words over all the answers together. "mattr" is None (not
    judged) with fewer than 40 words."""
    tokens = []
    for answer in answers:
        tokens.extend(words_of(_normalized(answer)))
    value = mattr(tokens) if len(tokens) >= MIN_VOCAB_WORDS else None
    return {"word_count": len(tokens), "distinct_words": len(set(tokens)),
            "mattr": round(value, 3) if value is not None else None}


# ---------- clarity ----------

# Phrases that explain why or how. ("for example" and "for instance" count as
# detail, below, not here.)
_REASON_PATTERN = re.compile(
    r"\b(because|so that|therefore|as a result|which means|that is why|that's why|"
    r"in order to|this helped|which helped|due to|thanks to)\b")

# Answers that say nothing definite. Not Day 25's longer list: that one includes
# "market rate" and "negotiable", which are salary answers, and "a few", which is
# ordinary in a sentence about projects.
_UNCLEAR_PHRASES = ["not sure", "no idea", "it depends", "many things", "lot of things",
                    "something like that", "stuff like that", "whatever"]


def sentence_length_score(mean_words):
    """100 for an average of 8 to 25 words a sentence, falling to 0 at 4 (clipped,
    telegraphic) and at 45 (run-on)."""
    if mean_words is None:
        return None
    if mean_words < 8:
        return max(0.0, min(100.0, (mean_words - 4) * 100 / 4))
    if mean_words > 25:
        return max(0.0, min(100.0, (45 - mean_words) * 100 / 20))
    return 100.0


def measure_clarity(answers):
    """Four parts, each 0-100, averaged by the scorer:
    - explains: share of long answers (25+ words) that say why or how
    - detail:   share of long answers with something concrete (Day 34's check)
    - sentences: how sensible the sentence length is (None without punctuation)
    - directness: 100 minus how many "not sure / it depends" phrases per 100 words
    """
    long_answers = reasons = details = 0
    sentence_words = sentence_count = 0
    unclear = word_count = 0
    for answer in answers:
        text = _normalized(answer)
        lowered = text.lower()
        words = words_of(text)
        word_count += len(words)
        unclear += sum(lowered.count(p) for p in _UNCLEAR_PHRASES)
        sentences = split_sentences(text)
        if sentences:
            sentence_count += len(sentences)
            sentence_words += sum(len(words_of(s)) for s in sentences)
        if len(words) >= LONG_ANSWER_WORDS:
            long_answers += 1
            reasons += 1 if _REASON_PATTERN.search(lowered) else 0
            details += 1 if analyze_answer(text)["has_example"] else 0
    mean_words = round(sentence_words / sentence_count, 1) if sentence_count else None
    unclear_rate = _rate(unclear, word_count)
    return {
        "long_answers": long_answers,
        "explains": round(reasons * 100 / long_answers, 1) if long_answers else None,
        "detail": round(details * 100 / long_answers, 1) if long_answers else None,
        "mean_sentence_words": mean_words,
        "sentences": sentence_length_score(mean_words),
        "unclear_phrases": unclear, "unclear_rate": unclear_rate,
        "directness": round(max(0.0, 100 - 25 * unclear_rate), 1) if word_count else None,
    }


# ---------- structure ----------

_SEQUENCE_PATTERN = re.compile(
    r"\b(first|firstly|second|secondly|then|after that|next|however|but|although|while)\b")
_OUTCOME_PATTERN = re.compile(
    r"\b(result|outcome|in the end|finally|as a result|learned|learnt|achieved|improved|reduced|"
    r"increased|delivered|completed|resolved|overall|in summary|which helped|so we)\b")


def structure_of(text):
    """For one answer: 40 points for support (an example, a number or a reason),
    20 for a sequence or contrast word (first, then, but), 40 for saying how it
    ended or what came of it. An answer that makes its point, backs it up and
    says what came of it scores 100."""
    lowered = text.lower()
    support = bool(analyze_answer(text)["has_example"] or _REASON_PATTERN.search(lowered))
    sequence = bool(_SEQUENCE_PATTERN.search(lowered))
    outcome = bool(_OUTCOME_PATTERN.search(lowered))
    return {"score": 40 * support + 20 * sequence + 40 * outcome,
            "support": support, "sequence": sequence, "outcome": outcome}


def measure_structure(answers):
    """Average structure of the long answers (25+ words). Shorter answers are
    not judged on structure. "score" is None when no answer was long enough."""
    scored = []
    for answer in answers:
        text = _normalized(answer)
        if len(words_of(text)) >= LONG_ANSWER_WORDS:
            scored.append(structure_of(text))
    return {
        "answers_judged": len(scored),
        "score": round(sum(s["score"] for s in scored) / len(scored), 1) if scored else None,
        "with_support": sum(s["support"] for s in scored),
        "with_sequence": sum(s["sequence"] for s in scored),
        "with_outcome": sum(s["outcome"] for s in scored),
    }


# ---------- Honest gaps ----------
#
# - Text only. Speech pace, tone, pronunciation and accent are not measured,
#   because there is no audio anywhere in this repo (PRD Phase 16 lists pace and
#   tone; they need the voice layer of Phase 11-14). Nothing here pretends to.
# - Filler words can only be counted if the speech recognizer kept them. If it
#   strips them, every candidate looks filler-free. Nothing in this repo has run
#   on real audio, so whether a recognizer keeps them is not known.
# - Fluency is read from written repetitions and restarts. Real fluency is also
#   pauses and rhythm, which text cannot show.
# - The grammar list is three rules. It misses most errors and flags none of the
#   spoken-English habits, so it separates candidates very little. That is why
#   its weight is low.
# - "Has a reason / an example / an outcome" are word patterns. They do not check
#   the content is true, relevant or well explained. A long answer that says
#   nothing but has "because" and a number in it scores well on structure.
# - Confidence level and response relevance, also listed in PRD Phase 16, are not
#   measured here: relevance needs the question matched to the answer, and the
#   Day 27 hedge and uncertainty signals were left out on purpose (hedging is a
#   politeness habit in some varieties of English, so it would score culture).
# - English only, and none of the word lists or limits have been tried on real
#   interviews.