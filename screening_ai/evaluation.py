"""
Day 30 -- Screening system evaluation.

Runs a set of labelled candidate answers through the real Day 24-25
pipeline (process_transcript -> build_semantic_answer) and compares what the
system decided with what a human said it should be.

The labelled answers live in data/screening_eval/labelled_answers.json.
Each one has a human_label (usable / unclear / declined / asked_to_clarify /
off_topic / silence) and, where it makes sense, the value that should have
been picked up (for example "15 LPA" -> 1500000).

Two numbers matter most, and they are reported separately on purpose:
- false rejections: the human says the answer is usable, but the system
  flagged it (vague, off-topic, ...) or kept the wrong value. A candidate
  who gave a good answer ends up looking like a weak one.
- false accepts: the human says the answer is NOT usable (unclear, declined,
  confused, off-topic, silence), but the system counted it as answered.

Run from the repo root:
    python -m screening_ai.evaluation

Honest gaps:
- The answers are written by hand, not recorded from real calls (there is
  still no telephony or speech-to-text), and the labels were drafted by the
  developer and then reviewed by one human. That is a small, single-reviewer
  set, good for catching obvious misses, not for claiming real-world
  accuracy.
- Each answer is judged on its own. Whether a whole call should pass is a
  separate question.
"""

import json
import sys

from screening_ai.answer_understanding import build_semantic_answer
from screening_ai.transcript_processor import process_transcript

DEFAULT_PATH = "data/screening_eval/labelled_answers.json"

# What the system's intent means in the human's vocabulary.
_INTENT_TO_LABEL = {
    "answered": "usable",
    "vague": "unclear",
    "partial_answer": "unclear",
    "off_topic": "off_topic",
    "no_answer": "silence",
    "declined": "declined",
    "clarification_request": "asked_to_clarify",
}


def load_labelled_answers(path=DEFAULT_PATH):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def system_label(intent):
    return _INTENT_TO_LABEL.get(intent, "unclear")


def _comparable_value(answer):
    """The part of the parsed value a human label can be checked against."""
    value = answer["value"]
    kind = answer["expected_answer_type"]
    if kind == "currency" and isinstance(value, dict):
        return value.get("amount")
    return value


def values_match(expected, actual, expected_answer_type):
    if actual is None:
        return False
    if expected_answer_type == "list":
        return sorted(expected) == sorted(actual)
    if expected_answer_type == "number":
        return abs(float(expected) - float(actual)) < 0.01
    return expected == actual


def run_answer(item, canonical_skills):
    """Runs one labelled answer through the real pipeline."""
    kind = item["expected_answer_type"]
    record = process_transcript(
        transcript_id=item["id"], candidate_id="eval", job_id="eval", question_id=item["id"],
        raw_text=item["text"], expected_answer_type=kind,
        canonical_skills=canonical_skills if kind == "list" else None,
    )
    return build_semantic_answer(record, item["category"], canonical_skills=canonical_skills)


def evaluate(path=DEFAULT_PATH):
    data = load_labelled_answers(path)
    skills = data.get("canonical_skills")
    rows = []
    for item in data["answers"]:
        answer = run_answer(item, skills)
        got = system_label(answer["intent"])
        row = {
            "id": item["id"],
            "category": item["category"],
            "text": item["text"],
            "human": item["human_label"],
            "system": got,
            "label_ok": got == item["human_label"],
            "value_checked": "expected_value" in item,
            "value_ok": None,
            "expected_value": item.get("expected_value"),
            "actual_value": _comparable_value(answer),
        }
        if row["value_checked"]:
            row["value_ok"] = values_match(item["expected_value"], row["actual_value"],
                                           item["expected_answer_type"])
        rows.append(row)

    total = len(rows)
    label_ok = sum(r["label_ok"] for r in rows)
    value_rows = [r for r in rows if r["value_checked"]]
    value_ok = sum(r["value_ok"] for r in value_rows)

    # human says usable, but system flagged it or kept the wrong value
    false_rejections = [
        r for r in rows
        if r["human"] == "usable" and (r["system"] != "usable" or r["value_ok"] is False)
    ]
    # human says not usable, but system counted it as answered
    false_accepts = [r for r in rows if r["human"] != "usable" and r["system"] == "usable"]

    usable_total = sum(1 for r in rows if r["human"] == "usable")
    not_usable_total = total - usable_total
    return {
        "total": total,
        "label_correct": label_ok,
        "label_accuracy": round(label_ok / total, 4),
        "value_checked": len(value_rows),
        "value_correct": value_ok,
        "usable_total": usable_total,
        "false_rejections": len(false_rejections),
        "false_rejection_rate": round(len(false_rejections) / usable_total, 4) if usable_total else None,
        "not_usable_total": not_usable_total,
        "false_accepts": len(false_accepts),
        "false_accept_rate": round(len(false_accepts) / not_usable_total, 4) if not_usable_total else None,
        "misses": [r for r in rows if not r["label_ok"] or r["value_ok"] is False],
        "rows": rows,
    }


def format_summary(result):
    lines = [
        f"Answers tested:           {result['total']}",
        f"Label matches human:      {result['label_correct']} of {result['total']}"
        f" ({result['label_accuracy'] * 100:.1f}%)",
        f"Values read correctly:    {result['value_correct']} of {result['value_checked']}",
        f"False rejections:         {result['false_rejections']} of {result['usable_total']} usable answers"
        f" ({result['false_rejection_rate'] * 100:.1f}%)",
        f"False accepts:            {result['false_accepts']} of {result['not_usable_total']} not-usable answers"
        f" ({result['false_accept_rate'] * 100:.1f}%)",
        "",
        "Misses:",
    ]
    for r in result["misses"]:
        detail = f"human={r['human']}, system={r['system']}"
        if r["value_ok"] is False:
            detail += f", value wanted {r['expected_value']} got {r['actual_value']}"
        lines.append(f"  {r['id']} [{r['category']}] \"{r['text']}\" -> {detail}")
    return "\n".join(lines)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PATH
    print(format_summary(evaluate(path)))