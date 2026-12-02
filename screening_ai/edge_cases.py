"""
Day 31 -- Edge cases and failure handling (the error-handling framework).

Days 24-30 assume the transcript they receive is a clean piece of English
text. A real call is not like that: the line is noisy, the speech-to-text
gives up on a word, the candidate switches into Hindi halfway through a
sentence, or something in our own code throws on an odd input. This module
sits in front of the Day 24 / Day 25 functions and answers one question
before any analysis happens: **can this answer be read at all?**

What it covers, matching the brief:

- Poor audio and background noise -- from the two signals text can actually
  carry: noise markers a speech-to-text service leaves in the transcript
  ("[inaudible]", "[noise]") and the service's own confidence score.
- Language mixing -- English with Hindi words (Hinglish) is read, with the
  Hindi numbers-with-units converted ("paanch saal" -> "5 years"); an answer
  that is only in Devanagari / Malayalam / Tamil script cannot be read yet
  and is reported as such, not guessed at.
- Missing answers -- silence and empty text still go through the Day 24
  silence path; blank / punctuation-only text is treated as silence.
- Safety fallbacks -- safe_build_answer() never raises. Whatever goes wrong,
  the caller gets back a normal answer object plus a reason code.

Everything here works on text. There is still no audio, no telephony and no
speech-to-text in this repo, so "poor audio" means "the transcript says so".
See the honest-gaps note at the bottom.
"""

import re

from screening_ai.answer_understanding import build_semantic_answer
from screening_ai.transcript_processor import process_transcript
from utils.logger import get_logger

logger = get_logger(__name__)


# ---------- problem codes ----------
# One code per reason an answer could not be read. The plain-words reason is
# what a recruiter would be shown, so it says what went wrong with the call,
# not that the candidate failed to answer.

UNINTELLIGIBLE = "unintelligible"
LOW_CONFIDENCE = "low_confidence"
UNSUPPORTED_LANGUAGE = "unsupported_language"
BAD_INPUT = "bad_input"
PROCESSING_ERROR = "processing_error"

PROBLEM_REASONS = {
    UNINTELLIGIBLE: "the line was too noisy or unclear to understand",
    LOW_CONFIDENCE: "speech recognition was not confident about what was said",
    UNSUPPORTED_LANGUAGE: "candidate answered in a language the screening cannot read yet",
    BAD_INPUT: "the answer text was missing or not readable",
    PROCESSING_ERROR: "the system could not process this answer",
}

# Below this speech-to-text confidence the transcript is not trusted. A
# starting value, not tuned: this repo has no real confidence scores yet.
MIN_CONFIDENCE = 0.5


# ---------- poor audio / background noise ----------

_NOISE_WORDS = (
    "inaudible", "unintelligible", "indistinct", "noise", "crosstalk",
    "static", "music", "unclear", "background", "garbled", "cross-talk",
)

# "[inaudible]", "(background noise)", "<static>" -- the markers speech-to-text
# services leave where they could not make out the words.
_NOISE_MARKER = re.compile(
    r"[\[\(<][^\]\)>]{0,40}?\b(?:" + "|".join(_NOISE_WORDS) + r")\b[^\]\)>]{0,40}?[\]\)>]",
    re.IGNORECASE,
)

_HAS_WORD_CHAR = re.compile(r"\w", re.UNICODE)
_WHITESPACE = re.compile(r"\s+")


def strip_noise_markers(text):
    """Returns (text with the markers removed, how many markers there were)."""
    cleaned, count = _NOISE_MARKER.subn(" ", text)
    return _WHITESPACE.sub(" ", cleaned).strip(), count


# ---------- language mixing ----------

# Unicode blocks for the three Indian scripts the PRD names (Phase 4: Hindi,
# Malayalam, Tamil). Any other non-Latin script is reported as "other".
_SCRIPT_RANGES = {
    "hi": (0x0900, 0x097F),   # Devanagari
    "ta": (0x0B80, 0x0BFF),   # Tamil
    "ml": (0x0D00, 0x0D7F),   # Malayalam
}

# Hindi written in English letters. Only words that are not also ordinary
# English words -- "do" and "main" are left out on purpose.
_HINDI_NUMBERS = {
    "ek": 1, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5,
    "chhe": 6, "chhah": 6, "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
    "solah": 16, "satrah": 17, "atharah": 18, "unees": 19, "bees": 20,
    "pachees": 25, "tees": 30, "dedh": 1.5, "dhai": 2.5,
    # "do" is also an English word, so it only counts when a unit follows it
    # (see _HINDI_NUMBER_WITH_UNIT) -- never as a lone Hinglish word.
}
_HINDI_UNITS = {
    "saal": "year", "sal": "year", "varsh": "year",
    "mahine": "month", "mahina": "month",
    "din": "day", "hafte": "week", "hafta": "week",
    "lakh": "lakh", "lakhs": "lakh",
}
_HINGLISH_WORDS = {
    "haan", "han", "nahi", "nahin", "ji", "kya", "hai", "hain", "hoon", "mera", "meri",
    "mere", "mujhe", "hum", "humara", "aap", "aapka", "kaam", "theek", "thik", "achha",
    "accha", "lekin", "aur", "abhi", "bilkul", "matlab", "thoda", "bahut", "kitna",
    "karta", "karti", "raha", "rahi", "rahe", "tha", "thi", "kuch", "koi", "sab", "mein",
    "ka", "ki", "ke",
} | set(_HINDI_NUMBERS) | set(_HINDI_UNITS)

_LATIN_WORD = re.compile(r"[A-Za-z']+")

_HINDI_NUMBER_WITH_UNIT = re.compile(
    r"\b(" + "|".join(sorted(list(_HINDI_NUMBERS) + ["do"], key=len, reverse=True)) + r"|\d+(?:\.\d+)?)"
    r"\s+(" + "|".join(sorted(_HINDI_UNITS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)


def hinglish_to_english_units(text):
    """"paanch saal" -> "5 years", "do mahine" -> "2 months", "15 saal" ->
    "15 years". Only a number followed by a Hindi unit is touched, so ordinary
    English ("do you know") is never changed. This is for the parser; the
    candidate's own words are always kept as raw_text."""
    def _replace(match):
        number_word, unit_word = match.group(1).lower(), match.group(2).lower()
        if number_word == "do":
            number = 2
        elif number_word in _HINDI_NUMBERS:
            number = _HINDI_NUMBERS[number_word]
        else:
            number = float(number_word)
            number = int(number) if number == int(number) else number
        unit = _HINDI_UNITS[unit_word]
        return f"{number} {unit}" + ("" if number == 1 else "s")

    return _HINDI_NUMBER_WITH_UNIT.sub(_replace, text)


# Hindi function words that carry no information for the parser ("mujhe ...
# ka ... hai"). Dropped from what the parser sees, only when the answer is
# mixed-language. "aur" and "ya" mean "and" and "or", which matter for skill
# lists, so they are translated instead of dropped.
_HINDI_GLUE = {"mujhe", "mera", "meri", "mere", "hai", "hain", "hoon", "hun", "ka", "ki", "ke", "mein", "kya"}
_HINDI_JOINERS = {"aur": "and", "ya": "or"}


def _has_non_latin_letter(word):
    return any(ch.isalpha() and ord(ch) >= 0x250 for ch in word)


def text_for_parser(text, language):
    """What the Day 24 parser should see. Hindi number-with-unit phrases are
    converted; and when the answer mixes languages, the Hindi filler words and
    any native-script words are left out so the English words and digits that
    carry the answer are not drowned. The original text is never changed."""
    text = hinglish_to_english_units(text)
    if not language["mixed"]:
        return text
    kept = []
    for word in text.split():
        bare = word.strip(".,!?;:").lower()
        if _has_non_latin_letter(word) or bare in _HINDI_GLUE:
            continue
        kept.append(_HINDI_JOINERS.get(bare, word))
    return " ".join(kept)


def detect_language(text):
    """Which script(s) the answer is in, and whether English and Hindi are
    mixed. `unsupported` is True when the answer is in a non-Latin script with
    next to no English in it, which the Day 24 parser cannot read."""
    script_letters = {}
    latin_letters = 0
    for ch in text:
        if not ch.isalpha():
            continue
        code = ord(ch)
        if code < 0x250:
            latin_letters += 1
            continue
        for name, (low, high) in _SCRIPT_RANGES.items():
            if low <= code <= high:
                script_letters[name] = script_letters.get(name, 0) + 1
                break
        else:
            script_letters["other"] = script_letters.get("other", 0) + 1

    non_latin_letters = sum(script_letters.values())
    latin_words = _LATIN_WORD.findall(text)
    hinglish = [w for w in latin_words if w.lower() in _HINGLISH_WORDS]
    if len(hinglish) < 2:
        hinglish = []  # one stray word is not evidence of a language

    native_script = max(script_letters, key=script_letters.get) if script_letters else None
    if non_latin_letters > latin_letters:
        language = native_script
    elif hinglish and len(hinglish) * 2 > len(latin_words):
        language = "hi"  # Hindi in English letters
    else:
        language = "en"

    mixed = bool(
        (non_latin_letters and latin_words)
        or (hinglish and len(latin_words) > len(hinglish))
    )
    return {
        "language": language,
        "native_script": native_script,
        "mixed": mixed,
        "hinglish_words": hinglish,
        "unsupported": bool(non_latin_letters and len(latin_words) < 2),
    }


# ---------- is this answer readable? ----------

def check_answer(raw_text, confidence_level=None, call_language="en"):
    """Decides whether an answer can be read, before any analysis.

    status is one of:
      "ok"                  -- readable (it may still be noisy or mixed-language)
      "silence"             -- nothing there (None, blank, or only punctuation)
      "unintelligible"      -- the transcript is only noise markers
      "low_confidence"      -- speech recognition itself was not confident
      "unsupported_language" -- answered in a script the parser cannot read
      "bad_input"           -- not text at all
    """
    result = {
        "status": "ok", "detail": None, "noise_markers": 0,
        "language": call_language, "language_mixed": False,
    }

    if raw_text is None:
        result.update(status="silence")
        return result
    if not isinstance(raw_text, str):
        result.update(status=BAD_INPUT, detail=f"expected text, got {type(raw_text).__name__}")
        return result

    cleaned, markers = strip_noise_markers(raw_text)
    result["noise_markers"] = markers

    if not _HAS_WORD_CHAR.search(cleaned):
        # Either nothing at all / only punctuation (a pause: silence), or the
        # transcript held nothing but noise markers (a bad line).
        result.update(status=UNINTELLIGIBLE if markers else "silence")
        return result

    if isinstance(confidence_level, (int, float)) and not isinstance(confidence_level, bool):
        if confidence_level < MIN_CONFIDENCE:
            result.update(status=LOW_CONFIDENCE, detail=f"confidence {confidence_level}")
            return result

    language = detect_language(cleaned)
    result["language"] = language["language"]
    result["language_mixed"] = language["mixed"]
    if language["unsupported"] and call_language == "en":
        result.update(status=UNSUPPORTED_LANGUAGE, detail=f"answer is in {language['language']} script")
    return result


# ---------- the safety wrapper ----------

def _problem_answer(question_id, category, expected_answer_type, raw_text, problem, detail=None):
    """The same shape build_semantic_answer returns, for an answer that could
    not be read. Intent is "no_answer" so scoring and the report, which only
    know the Day 25 intents, still work; edge_case says why."""
    return {
        "question_id": question_id,
        "category": category,
        "expected_answer_type": expected_answer_type,
        "intent": "no_answer",
        "value": None,
        "normalized_text": None,
        "raw_text": raw_text if isinstance(raw_text, str) else None,
        "needs_follow_up": True,
        "edge_case": problem,
        "edge_case_reason": PROBLEM_REASONS[problem],
        "edge_case_detail": detail,
        "language_mixed": False,
    }


def safe_process_transcript(
    *, transcript_id, candidate_id, job_id, question_id, raw_text, expected_answer_type,
    confidence_level=None, language=None, canonical_skills=None, partial=False,
    interrupted=False, timestamp=None, call_language="en",
):
    """The readable-answer layer at the Day 24 level: same inputs as
    process_transcript, but returns (record, check).

    The record is an ordinary Day 24 transcript record. The parser is given
    the cleaned text (noise markers removed, Hindi number-with-unit phrases
    converted, and in a mixed-language answer the Hindi filler words and
    native-script words left out); raw_text on the record is always the
    original. An answer that cannot be read (a bad line, low confidence, an
    unsupported script, text that is not text) becomes a silence record, and
    record["edge_case"] says why; otherwise record["edge_case"] is None.

    This is the one place that decides how an answer is cleaned, so the live
    call (safe_build_answer) and the after-call report read it identically.
    """
    check = check_answer(raw_text, confidence_level=confidence_level, call_language=call_language)

    if check["status"] in PROBLEM_REASONS:
        logger.info("Answer %s could not be read: %s", question_id, check["status"])
        text_for_parser_value = None  # nothing readable: treated as silence
    elif check["status"] == "silence":
        text_for_parser_value = None
    else:
        cleaned, _ = strip_noise_markers(raw_text)
        text_for_parser_value = text_for_parser(cleaned, detect_language(cleaned))

    arguments = dict(
        transcript_id=transcript_id, candidate_id=candidate_id, job_id=job_id,
        question_id=question_id, expected_answer_type=expected_answer_type,
        confidence_level=confidence_level, language=language or check["language"],
        canonical_skills=canonical_skills, partial=partial, interrupted=interrupted,
        timestamp=timestamp,
    )
    try:
        record = process_transcript(raw_text=text_for_parser_value, **arguments)
    except Exception as exc:  # one bad answer must not stop the rest
        logger.exception("Could not process answer %s", question_id)
        check = {
            "status": PROCESSING_ERROR, "detail": f"{type(exc).__name__}: {exc}",
            "noise_markers": 0, "language": call_language, "language_mixed": False,
        }
        record = process_transcript(raw_text=None, **arguments)

    record["raw_text"] = raw_text if isinstance(raw_text, str) else None
    record["edge_case"] = check["status"] if check["status"] in PROBLEM_REASONS else None
    return record, check


def safe_build_answer(
    *, transcript_id, candidate_id, job_id, question_id, raw_text, expected_answer_type, category,
    confidence_level=None, canonical_skills=None, partial=False, interrupted=False,
    call_language="en", language=None,
):
    """Raw answer text in, (semantic answer, check) out -- and never raises.

    Readable answers go through safe_process_transcript and the Day 25
    build_semantic_answer. Unreadable answers, and any exception, come back as
    an ordinary answer object with intent "no_answer" and an edge_case code.
    """
    try:
        record, check = safe_process_transcript(
            transcript_id=transcript_id, candidate_id=candidate_id, job_id=job_id,
            question_id=question_id, raw_text=raw_text, expected_answer_type=expected_answer_type,
            confidence_level=confidence_level, language=language, canonical_skills=canonical_skills,
            partial=partial, interrupted=interrupted, call_language=call_language,
        )
        if check["status"] in PROBLEM_REASONS:
            answer = _problem_answer(
                question_id, category, expected_answer_type, raw_text, check["status"], check["detail"]
            )
            return answer, check

        answer = build_semantic_answer(record, category, canonical_skills=canonical_skills)
        answer["edge_case"] = None
        answer["language_mixed"] = check["language_mixed"]
        return answer, check
    except Exception as exc:  # the whole point: one bad answer must not end the call
        logger.exception("Could not process answer %s", question_id)
        check = {
            "status": PROCESSING_ERROR, "detail": f"{type(exc).__name__}: {exc}",
            "noise_markers": 0, "language": call_language, "language_mixed": False,
        }
        answer = _problem_answer(
            question_id, category, expected_answer_type, raw_text, PROCESSING_ERROR, check["detail"]
        )
        return answer, check


# ---------- Honest gaps ----------
#
# - No audio. "Poor audio" here means the transcript carries noise markers or
#   a low confidence score. If the speech-to-text service returns neither
#   (confidence_level is None in every record today), a noisy line that still
#   produced wrong words is read as if it were right. Nothing here can hear.
# - MIN_CONFIDENCE (0.5) is a starting value. There are no real confidence
#   scores in this repo to tune it on.
# - Hindi in English letters is detected from a short word list, and only
#   "<number> <unit>" phrases are converted ("paanch saal", "do mahine").
#   Other Hindi words are flagged, not translated.
# - An answer in Devanagari, Tamil or Malayalam script is reported as
#   unsupported, not translated. Mixed script with two or more English words
#   is read as English; the other words are ignored by the parser.
# - Native-script digits (for example Devanagari numerals) are not read.
# - An unreadable answer is given intent "no_answer", because that is the
#   only Day 25 intent that fits and scoring / the report know only those. So
#   after the call, Day 26 scores a bad line like silence and the Day 28
#   report says "no answer given". The call flow (call_flow.py) retries such
#   questions so the final answer usually comes from a better attempt, but
#   when it does not, the report cannot yet say "bad line" instead.