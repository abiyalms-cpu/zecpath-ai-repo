"""
Day 33 -- builds an HR interview question bank for one role and one
candidate level.

Input: a role title, the candidate's level (fresher / experienced) and the
role type (technical / non_technical). Output: the interview's questions, in
the order they are asked, each already tagged with its category and phase.

Where the three inputs come from in this repo:
- role title    the parsed job description (data/parsed_jds/<job>.json)
- level         the candidate's total experience in months, from the resume
                (data/experience/). Under LEVEL_CUTOFF_MONTHS is a fresher.
- role type     scoring_engine.weight_profiles.JD_PROFILE_MAP: a job whose
                scoring profile is "technical" is technical, every other known
                job is non_technical. An unknown job gives None, and the
                caller has to choose; nothing is guessed.
"""

import json
from pathlib import Path

from interview_ai.hr_categories import CATEGORY_KEYS, phase_of
from interview_ai.hr_question_templates import LEVELS, ROLE_TYPES, SLOTS
from scoring_engine.weight_profiles import JD_PROFILE_MAP

# Under this many months of total experience a candidate is a fresher. A
# starting value: in the 33 resume files in data/experience/ the freshers have
# 0 to 4 months and everyone else has 34 or more, so any cut-off in that gap
# gives the same split today. It has not been tested on a wider set of resumes.
LEVEL_CUTOFF_MONTHS = 12


def experience_level_from_months(total_months, cutoff=LEVEL_CUTOFF_MONTHS):
    """"fresher" or "experienced", or None when the resume gave no experience
    figure at all (a missing figure is not the same as zero)."""
    if total_months is None:
        return None
    return "fresher" if total_months < cutoff else "experienced"


def role_type_for_job(job_id):
    """"technical" or "non_technical" for one of the known jobs, else None."""
    profile = JD_PROFILE_MAP.get(job_id)
    if profile is None:
        return None
    return "technical" if profile == "technical" else "non_technical"


def _matches(variant, level, role_type):
    return (variant["level"] in (None, level)) and (variant["role_type"] in (None, role_type))


def _specificity(variant):
    return (variant["level"] is not None) + (variant["role_type"] is not None)


def resolve_variant(slot, level, role_type):
    """The most specific variant of a slot that fits this level and role type.
    Raises if none fits or two equally specific ones do, because either means
    the templates are wrong."""
    fitting = [v for v in slot["variants"] if _matches(v, level, role_type)]
    if not fitting:
        raise ValueError(f"slot {slot['slot']} has no variant for {level} / {role_type}")
    best = max(_specificity(v) for v in fitting)
    top = [v for v in fitting if _specificity(v) == best]
    if len(top) > 1:
        raise ValueError(f"slot {slot['slot']} has {len(top)} equally specific variants for {level} / {role_type}")
    return top[0]


def build_hr_question_bank(role_title, level, role_type, job_id=None):
    """The HR interview questions for one role and one candidate level.

    `level` and `role_type` are required. Passing None raises, so a missing
    value is noticed instead of quietly treated as one of the two groups."""
    if level not in LEVELS:
        raise ValueError(f"level must be one of {LEVELS}, got {level!r}")
    if role_type not in ROLE_TYPES:
        raise ValueError(f"role_type must be one of {ROLE_TYPES}, got {role_type!r}")

    job_key = job_id or "generic"
    questions = []
    for slot in SLOTS:
        variant = resolve_variant(slot, level, role_type)
        questions.append({
            "id": f"hr_{job_key}_{slot['slot']}",
            "slot": slot["slot"],
            "category": slot["category"],
            "phase": phase_of(slot["category"]),
            "text": variant["text"].format(role_title=role_title),
            "expected_answer_type": slot["expected_answer_type"],
            "follow_up": dict(slot["follow_up"]),
            "variant": {"level": variant["level"], "role_type": variant["role_type"]},
            "language": "en",
        })

    return {
        "job_id": job_id,
        "role_title": role_title,
        "level": level,
        "role_type": role_type,
        "questions": questions,
    }


def build_hr_question_bank_for_candidate(candidate_id, job_id, jd_dir="data/parsed_jds"):
    """The bank for a real candidate and a real job in this repo. Reads the
    role title from the parsed job description and the candidate's total
    experience from the resume data. Raises if the level or the role type
    cannot be worked out, because the caller should decide, not the builder."""
    from screening_ai.screening_scoring import load_resume_cross_check

    jd_path = Path(jd_dir) / f"{job_id}.json"
    role_title = json.loads(jd_path.read_text(encoding="utf-8")).get("title") or job_id

    months = load_resume_cross_check(candidate_id)["resume_experience_months"]
    level = experience_level_from_months(months)
    if level is None:
        raise ValueError(f"no experience figure on file for {candidate_id}; choose the level explicitly")

    role_type = role_type_for_job(job_id)
    if role_type is None:
        raise ValueError(f"job {job_id!r} is not in the known job list; choose the role type explicitly")

    return build_hr_question_bank(role_title, level, role_type, job_id=job_id)


def questions_in_order(bank):
    """The bank's questions sorted into asking order (category order, then
    slot order). build_hr_question_bank already returns them this way; this is
    for a bank that was edited or merged by hand."""
    order = {key: index for index, key in enumerate(CATEGORY_KEYS)}
    slot_order = {slot["slot"]: index for index, slot in enumerate(SLOTS)}
    return sorted(bank["questions"], key=lambda q: (order.get(q["category"], 99), slot_order.get(q["slot"], 99)))


# ---------- Honest gaps ----------
#
# - The fresher / experienced cut-off (12 months) and the technical /
#   non-technical split are simple rules, not tested on candidates. The role
#   type comes from a hand-made map of the 8 sample jobs, so a new job needs
#   an entry (or an explicit choice).
# - Level is about the candidate, role type is about the job, and the two are
#   independent: an experienced candidate for a fresher-friendly job still
#   gets the experienced wording.
# - Nothing here judges the quality of an answer. Scoring is PRD Phase 16 and
#   20 and is not built.