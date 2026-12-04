"""
Day 34 -- reading one HR answer to decide what kind of follow-up it needs.

The follow-up engine (hr_follow_up_engine.py) needs to know what an answer
LOOKS like before it can choose a follow-up. This module does only that: it
reads the text and puts the answer into one of six groups.

    none         there is no readable answer (silence, noise, unreadable)
    incomplete   too short to be an answer yet
    vague        long enough, but hedged or full of "not sure / it depends"
    no_example   clear enough, but nothing concrete: no example, number or event
    simple       clear and concrete, but light: short or lightly hedged
    confident    long, concrete, no hedging and not full of filler words

The rules are small and plain on purpose, so every label can be explained.
They reuse what the earlier days already built: the vague-phrase list from
Day 25 (answer_understanding) and the hedge and filler measures from Day 27
(behavioral_signals), so there is one idea of "vague" in the project.

Every result carries `reasons`, a list of plain-words sentences saying why the
answer got its label.
"""

import re

from screening_ai.answer_understanding import VAGUE_PHRASES
from screening_ai.behavioral_signals import HEDGE_WORDS, hesitation_score

# Starting values, not tuned on real interviews. An answer under 8 words is
# "incomplete"; one of 25 words or more, with concrete detail, can be "confident".
MIN_ANSWER_WORDS = 8
CONFIDENT_ANSWER_WORDS = 25

QUALITIES = ["none", "incomplete", "vague", "no_example", "simple", "confident"]

# Answers that gave the interviewer little to work with.
WEAK_QUALITIES = ("none", "incomplete", "vague")

# Something concrete: a number, a named kind of event, or "I did X". This is a
# crude test for "an example". It looks at wording only, not at whether the
# example is true or relevant.
_EXAMPLE_PATTERN = re.compile(
    r"\b(for example|for instance|such as|one time|once|when i|"
    r"last (?:year|month|semester)|in my (?:last|previous|current|final year|first)|"
    r"during my|at my (?:last|previous|current)|my (?:project|internship)|"
    r"i (?:built|led|created|developed|designed|managed|fixed|launched|handled|delivered|"
    r"organised|organized|worked on|worked with|solved|improved|reduced|increased))\b",
    re.IGNORECASE,
)
_DIGIT_PATTERN = re.compile(r"\d")


def _find_vague_phrase(lowered):
    for phrase in VAGUE_PHRASES:
        if phrase in lowered:
            return phrase
    return None


def analyze_answer(text, raw_text=None, status="answered"):
    """Reads one answer. `text` is the cleaned answer (normalized_text);
    `raw_text` is what was actually said, used only to measure filler words
    (the cleaning step removes them). `status` is the Day 33 response status:
    anything other than "answered" gives quality "none".

    Returns {"quality", "word_count", "has_example", "vague_phrase",
    "hedge_count", "hesitation", "reasons"}."""
    text = text or ""
    lowered = text.lower()
    words = text.split()
    word_count = len(words)

    has_example = bool(_EXAMPLE_PATTERN.search(text) or _DIGIT_PATTERN.search(text))
    vague_phrase = _find_vague_phrase(lowered)
    hedge_count = sum(1 for phrase in HEDGE_WORDS if phrase in lowered)
    hesitation = hesitation_score(raw_text if raw_text is not None else text)["level"]

    result = {
        "quality": None,
        "word_count": word_count,
        "has_example": has_example,
        "vague_phrase": vague_phrase,
        "hedge_count": hedge_count,
        "hesitation": hesitation,
        "reasons": [],
    }
    reasons = result["reasons"]

    if status != "answered" or word_count == 0:
        result["quality"] = "none"
        reasons.append("there is no readable answer")
    elif word_count < MIN_ANSWER_WORDS:
        result["quality"] = "incomplete"
        reasons.append(f"the answer was only {word_count} words")
    elif (vague_phrase or hedge_count >= 2) and not has_example:
        result["quality"] = "vague"
        if vague_phrase:
            reasons.append(f"it used a vague phrase: \"{vague_phrase}\"")
        if hedge_count >= 2:
            reasons.append(f"it was hedged {hedge_count} times")
    elif not has_example:
        result["quality"] = "no_example"
        reasons.append("it named no example, number or event")
    elif word_count >= CONFIDENT_ANSWER_WORDS and hedge_count == 0 and hesitation != "high":
        result["quality"] = "confident"
        reasons.append(f"it was {word_count} words, concrete, with no hedging")
    else:
        result["quality"] = "simple"
        if word_count < CONFIDENT_ANSWER_WORDS:
            reasons.append(f"it was concrete but short ({word_count} words)")
        if hedge_count:
            reasons.append("it was a little hedged")
        if hesitation == "high":
            reasons.append("it had a lot of filler words")
    return result


# ---------- Honest gaps ----------
#
# - This reads wording, not meaning. A long, confident-sounding answer that says
#   nothing is labelled "confident" if it has a number or an "I built" in it;
#   a short, exact answer is labelled "simple". Length and word lists are weak
#   stand-ins for understanding.
# - "Has an example" is a word pattern. It does not check the example is real,
#   relevant to the question or well explained.
# - A candidate who asks "what do you mean?" is read as a very short answer.
#   The screening call (screening_ai/call_flow.py) handles repeat and explain
#   requests; the HR interview does not yet.
# - The word lists are English only, and the 8 / 25 word limits have not been
#   tried on real interviews.