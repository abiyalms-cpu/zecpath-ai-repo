"""
Turns one raw speech-to-text answer into the `normalized_text` the schema in
TRANSCRIPT_DATA_ARCHITECTURE.md (section 4) already specified -- this module
just makes those rules real code instead of a table in a markdown file.

Each rule is keyed to `expected_answer_type`, exactly like the architecture
doc says, because a number and a yes/no answer need different cleanup; one
generic rule can't honestly serve both. `raw_text` is never modified by any
function here -- every rule only ever produces a new `normalized_text` value,
so the original spoken answer stays recoverable for audit.
"""

import re

from utils.logger import get_logger

logger = get_logger(__name__)


# ---------- shared building blocks ----------

FILLER_WORDS = {"um", "uh", "umm", "uhh", "hmm", "hmmm", "erm", "like", "you know", "so", "actually", "basically"}

# Matches a filler word only as a standalone word (not a substring of a real
# word, e.g. "like" must not strip the "like" inside "likely").
_FILLER_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in sorted(FILLER_WORDS, key=len, reverse=True)) + r")\b[,]?\s*",
    re.IGNORECASE,
)

_WHITESPACE_PATTERN = re.compile(r"\s+")


def strip_filler_words(text):
    """Remove standalone filler words and collapse repeated whitespace.
    Used as the first step by every answer type, not only free_text."""
    if not text:
        return ""
    cleaned = _FILLER_PATTERN.sub(" ", text)
    cleaned = _WHITESPACE_PATTERN.sub(" ", cleaned).strip()
    return cleaned


# Spoken number words, 0-99 -- the realistic range for "years of experience"
# questions, same ceiling the architecture doc names.
_ONES = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
    "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19,
}
_TENS = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90,
}


def spoken_number_to_digit(text):
    """Converts a spoken number phrase ("five", "twenty one", "twenty-five")
    to an int 0-99. Returns None if the phrase isn't a recognizable number in
    that range -- callers must not coerce that None to 0, see
    normalize_number_answer."""
    if text is None:
        return None
    cleaned = text.strip().lower().replace("-", " ")
    if cleaned.isdigit():
        value = int(cleaned)
        return value if 0 <= value <= 99 else None

    words = cleaned.split()
    if len(words) == 1 and words[0] in _ONES:
        return _ONES[words[0]]
    if len(words) == 1 and words[0] in _TENS:
        return _TENS[words[0]]
    if len(words) == 2 and words[0] in _TENS and words[1] in _ONES and _ONES[words[1]] < 10:
        return _TENS[words[0]] + _ONES[words[1]]
    return None


# ---------- per-type normalization rules ----------

def normalize_free_text(raw_text):
    """free_text: strip filler words, collapse whitespace, otherwise keep
    exactly as spoken -- this type is read by a person or a future NLP step,
    not parsed into a strict value."""
    return strip_filler_words(raw_text)


_TRAILING_UNIT_PATTERN = re.compile(r"\b(years?|yrs?|months?|decades?)\b\.?\s*$", re.IGNORECASE)

# Words people put around a number without changing it: "about seven years",
# "I have around eight years of experience in total". Dropped before the
# number is read. Deliberately NOT included: "few", "couple", "several" --
# those are not numbers, so those answers must stay unparsed.
_NUMBER_NOISE_PATTERN = re.compile(
    r"\b(a little over|just over|more than|approximately|roughly|around|about|nearly|almost|over|"
    r"i have|i've|i am|i'm|it's|it is|of experience|in total|in all|altogether|total|experience|"
    r"working|worked|been|for|now|already)\b",
    re.IGNORECASE,
)
_NO_EXPERIENCE_PATTERN = re.compile(
    r"\b(fresher|no experience|zero experience|no work experience|first job|just started|just graduated)\b",
    re.IGNORECASE,
)
_AND_A_HALF_PATTERN = re.compile(r"\s+and\s+a\s+half\b", re.IGNORECASE)


def normalize_number_answer(raw_text):
    """number: strip filler words, then convert a spoken number word to a
    digit. A value outside the recognizable 0-99 range is left as text and
    flagged, never silently coerced to 0 -- same honest-null discipline as
    scoring_engine's redistribution logic.

    Day 30 additions, all found by testing real phrasings: approximate
    wording ("about seven years"), "six and a half years", a count of months
    ("eighteen months" is 1.5 years, not 18), decades, and "fresher" / "no
    experience" meaning 0. Anything that is not clearly a number ("a few
    years", "quite a lot") is still left unparsed."""
    cleaned = strip_filler_words(raw_text)

    # "twenty five years" answers "how many years" with the unit spoken back
    # -- the unit itself isn't part of the number, so it's dropped before
    # matching, not treated as an unparseable phrase.
    trimmed = _NUMBER_NOISE_PATTERN.sub(" ", cleaned)
    trimmed = _WHITESPACE_PATTERN.sub(" ", trimmed).strip(" .,")

    half = 0.5 if _AND_A_HALF_PATTERN.search(trimmed) else 0.0
    trimmed = _AND_A_HALF_PATTERN.sub("", trimmed)

    unit_match = _TRAILING_UNIT_PATTERN.search(trimmed)
    unit = unit_match.group(1).lower() if unit_match else "years"
    without_unit = _TRAILING_UNIT_PATTERN.sub("", trimmed).strip(" .,")

    decimal_match = re.fullmatch(r"\d+\.\d+", without_unit)
    digit = float(without_unit) if decimal_match else spoken_number_to_digit(without_unit)
    if digit is None:
        # No number given. "fresher" / "my first job" mean none, but only
        # when no number was said at all: "this is my first job, two years
        # in" has a number we could not read, so it stays unparsed rather
        # than being recorded as 0.
        said_a_number = bool(re.search(r"\d", cleaned)) or any(
            word in _ONES or word in _TENS for word in re.findall(r"[a-z]+", cleaned.lower())
        )
        if _NO_EXPERIENCE_PATTERN.search(cleaned) and not said_a_number:
            return {"value": 0, "unparsed": False}
        return {"value": cleaned, "unparsed": True}

    value = digit + half
    if unit.startswith("month"):
        value = round(value / 12, 2)
    elif unit.startswith("decade"):
        value = value * 10
    if float(value).is_integer():
        value = int(value)
    return {"value": value, "unparsed": False}


_YES_VARIANTS = {
    "yes", "yeah", "yep", "yup", "sure", "of course", "definitely",
    # Hindi/Hinglish "yes", common on Indian calls (Day 30).
    "haan", "han ji", "ji haan", "ji han",
}
_NO_VARIANTS = {"no", "nope", "not really", "nah", "nahi", "nahin"}

# A leading yes/no followed by one of these is a conditional answer ("not
# really, but maybe if the package is good"), not a clean yes or no. Left as
# None so it is flagged for a follow-up instead of being recorded as a "No".
_CONDITIONAL_PATTERN = re.compile(r"\b(but|maybe|depends|perhaps|unless|if)\b", re.IGNORECASE)


def normalize_yes_no_answer(raw_text):
    """yes_no: map a closed set of real spoken variants to a boolean.
    Anything outside that closed set is left as None with the raw text kept
    separately -- a hedging answer ("maybe, depends") must not be forced into
    yes or no. A candidate rarely answers with the bare word alone ("uh yeah
    sure, definitely") so this checks for a leading matching phrase rather
    than requiring the whole cleaned answer to equal one exactly."""
    cleaned = strip_filler_words(raw_text).lower().strip(" .!")
    if not cleaned:
        return None
    if _CONDITIONAL_PATTERN.search(cleaned):
        return None

    # Multi-word variants first ("not really" must win over a bare "not").
    # The variant has to end at a word boundary: a plain startswith() read
    # "not sure" as "no" and "november" as "no".
    for variant in sorted(_NO_VARIANTS, key=len, reverse=True):
        if re.match(re.escape(variant) + r"\b", cleaned):
            return False
    for variant in sorted(_YES_VARIANTS, key=len, reverse=True):
        if re.match(re.escape(variant) + r"\b", cleaned):
            return True
    return None


_CURRENCY_WORDS_PATTERN = re.compile(r"\b(rupees?|rs\.?|inr|per\s+annum|per\s+month|p\.?a\.?)\b", re.IGNORECASE)
_LAKH_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*lakhs?", re.IGNORECASE)
_CRORE_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*crores?", re.IGNORECASE)
# "15 LPA" is lakhs per annum, and "20k" is twenty thousand (Day 30: both used
# to be stored as 15 and 20, with the unit lost).
_LPA_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*(?:lpa|l\.p\.a\.?)(?![a-z])", re.IGNORECASE)
_THOUSAND_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*k\b", re.IGNORECASE)
_PLAIN_NUMBER_PATTERN = re.compile(r"\d[\d,]*(?:\.\d+)?")


def normalize_currency_answer(raw_text, default_currency="INR"):
    """currency: strip filler words and currency words/symbols into one
    numeric value plus a currency code (defaults to INR, since every sample
    JD in this repo is an India-based role). Vague answers ("market rate",
    "negotiable") are kept as text, not forced into a number."""
    cleaned = strip_filler_words(raw_text)
    cleaned = _CURRENCY_WORDS_PATTERN.sub("", cleaned).strip()

    lpa_match = _LPA_PATTERN.search(cleaned)
    if lpa_match:
        amount = int(float(lpa_match.group(1)) * 100_000)
        return {"amount": amount, "currency": default_currency, "unparsed": False}

    thousand_match = _THOUSAND_PATTERN.search(cleaned)
    if thousand_match:
        amount = int(float(thousand_match.group(1)) * 1_000)
        return {"amount": amount, "currency": default_currency, "unparsed": False}

    lakh_match = _LAKH_PATTERN.search(cleaned)
    if lakh_match:
        amount = int(float(lakh_match.group(1)) * 100_000)
        return {"amount": amount, "currency": default_currency, "unparsed": False}

    crore_match = _CRORE_PATTERN.search(cleaned)
    if crore_match:
        amount = int(float(crore_match.group(1)) * 10_000_000)
        return {"amount": amount, "currency": default_currency, "unparsed": False}

    plain_match = _PLAIN_NUMBER_PATTERN.search(cleaned)
    if plain_match:
        amount = int(float(plain_match.group(0).replace(",", "")))
        return {"amount": amount, "currency": default_currency, "unparsed": False}

    # "fifteen lakhs" said in words: the number just before "lakh".
    spoken_lakh = re.search(r"([a-z\-]+(?:\s+[a-z\-]+)?)\s+lakhs?\b", cleaned.lower())
    if spoken_lakh:
        words = spoken_lakh.group(1).split()
        for span in (2, 1):
            if len(words) >= span:
                value = spoken_number_to_digit(" ".join(words[-span:]))
                if value is not None:
                    return {"amount": value * 100_000, "currency": default_currency, "unparsed": False}

    return {"value": cleaned, "unparsed": True}


_DAY_PATTERN = re.compile(r"(\d+)\s*day")
_WEEK_PATTERN = re.compile(r"(\d+)\s*week")
_MONTH_PATTERN = re.compile(r"(\d+)\s*month")
_IMMEDIATE_PHRASES = {"immediately", "right away", "i can join right away", "today", "tomorrow"}

_WORD_NUMBER_BEFORE_UNIT = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
}


def _word_number_before(unit_word, text):
    match = re.search(r"(\w+)\s*" + unit_word, text)
    if not match:
        return None
    token = match.group(1)
    if token.isdigit():
        return int(token)
    return _WORD_NUMBER_BEFORE_UNIT.get(token)


def _spoken_days_before_unit(text):
    """Spoken day counts ("thirty days", "forty five days", "sixty days").
    Notice periods are very often said this way, and _DAY_PATTERN only
    reads digits. Reuses spoken_number_to_digit (0-99)."""
    words = re.findall(r"[a-z]+", text.replace("-", " "))
    for i, word in enumerate(words):
        if word in ("day", "days"):
            for span in (2, 1):
                if i - span >= 0:
                    value = spoken_number_to_digit(" ".join(words[i - span:i]))
                    if value is not None:
                        return value
    return None


def normalize_duration_answer(raw_text):
    """duration: normalize to a number of days wherever the phrasing gives
    one ("one month" -> 30, "two weeks" -> 14, "immediately" -> 0). An
    unparseable duration stays as text rather than being guessed at."""
    cleaned = strip_filler_words(raw_text).lower()

    if cleaned.strip(" .!") in _IMMEDIATE_PHRASES:
        return {"days": 0, "unparsed": False}

    day_match = _DAY_PATTERN.search(cleaned)
    if day_match:
        return {"days": int(day_match.group(1)), "unparsed": False}

    spoken_days = _spoken_days_before_unit(cleaned)
    if spoken_days is not None:
        return {"days": spoken_days, "unparsed": False}

    if re.search(r"\bnext week\b", cleaned):
        return {"days": 7, "unparsed": False}
    if re.search(r"\bnext month\b", cleaned):
        return {"days": 30, "unparsed": False}

    week_match = _WEEK_PATTERN.search(cleaned)
    weeks = int(week_match.group(1)) if week_match else _word_number_before("week", cleaned)
    if weeks is not None:
        return {"days": weeks * 7, "unparsed": False}

    month_match = _MONTH_PATTERN.search(cleaned)
    months = int(month_match.group(1)) if month_match else _word_number_before("month", cleaned)
    if months is not None:
        return {"days": months * 30, "unparsed": False}

    return {"value": cleaned, "unparsed": True}


_LIST_SPLIT_PATTERN = re.compile(r",|\band\b", re.IGNORECASE)

# Words that, said just before a skill name, mean the candidate is denying
# that skill rather than claiming it ("not so much Mongo"). Kept small and
# literal on purpose -- this is a cue check, not sentiment analysis.
_NEGATION_CUE_PATTERN = re.compile(
    r"\b(not|no|never|without|n't|haven't|hasn't|don't|doesn't|didn't)\b", re.IGNORECASE
)


def _skill_key(value):
    return re.sub(r"[^a-z0-9]", "", value.lower())


def normalize_list_answer(raw_text, canonical_skills=None):
    """list: match the role's own mandatory-skill list (passed in as
    `canonical_skills`, the same names already filled into the question text
    by question_builder.py) against the candidate's answer, however it's
    phrased -- a direct list ("React, Node.js") or a sentence ("I've worked
    with React and Node.js, not so much Mongo"). A skill is only counted when
    it's actually mentioned, and dropped (not silently kept as a positive
    match) when a negation word appears in the few words right before it, so
    "not so much Mongo" does not get recorded as the candidate claiming
    MongoDB. Matching ignores case, spacing and punctuation, so "node js"
    still lands on the canonical "Node.js".

    If no canonical list is given there's nothing to check mentions against,
    so this falls back to a plain comma/"and" split instead."""
    cleaned = strip_filler_words(raw_text)

    if not canonical_skills:
        return [item.strip(" .") for item in _LIST_SPLIT_PATTERN.split(cleaned) if item.strip(" .")]

    words = cleaned.split()
    word_keys = [_skill_key(w) for w in words]

    matched = []
    for skill in canonical_skills:
        skill_key = _skill_key(skill)
        match_start = None
        for i in range(len(words)):
            for span in (1, 2, 3):
                if i + span > len(words):
                    continue
                if "".join(word_keys[i:i + span]) == skill_key:
                    match_start = i
                    break
            if match_start is not None:
                break
        if match_start is None:
            continue

        preceding_words = " ".join(words[max(0, match_start - 3):match_start])
        if _NEGATION_CUE_PATTERN.search(preceding_words):
            continue  # explicitly denied -- never recorded as a positive match

        matched.append(skill)
    return matched


# ---------- dispatcher ----------

NORMALIZERS = {
    "free_text": lambda raw, **kw: normalize_free_text(raw),
    "number": lambda raw, **kw: normalize_number_answer(raw),
    "yes_no": lambda raw, **kw: normalize_yes_no_answer(raw),
    "currency": lambda raw, **kw: normalize_currency_answer(raw),
    "duration": lambda raw, **kw: normalize_duration_answer(raw),
    "list": lambda raw, canonical_skills=None, **kw: normalize_list_answer(raw, canonical_skills),
}


def normalize_answer(raw_text, expected_answer_type, canonical_skills=None):
    """Single entry point: dispatches to the rule for `expected_answer_type`.
    Raises on an unknown type rather than silently falling back to free_text
    -- expected_answer_type is a fixed, closed vocabulary (Day 22), and a
    value outside it means something upstream is wrong, not that this
    function should guess."""
    if expected_answer_type not in NORMALIZERS:
        raise ValueError(
            f"Unknown expected_answer_type '{expected_answer_type}'. "
            f"Must be one of: {sorted(NORMALIZERS)}"
        )
    return NORMALIZERS[expected_answer_type](raw_text, canonical_skills=canonical_skills)