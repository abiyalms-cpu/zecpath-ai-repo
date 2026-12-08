"""
Zecpath AI -- Day 35 communication score demo.

Runs five hand-written interviews (five answers each, to the Day 33 HR
questions for a Software Engineer role) through the real interview state and
the real scorer, and prints what the score gives for each.

The answers are made up by the developer to show how the score behaves. They
are not real interviews and this is not a test of accuracy.

Run from the project root:  python communication_demo.py
"""

from interview_ai.communication_score import score_interview
from interview_ai.hr_interview_state import new_interview_state, record_response
from interview_ai.hr_question_builder import build_hr_question_bank

# The five questions the samples answer, by slot.
ASKED = ["self_introduction_01", "career_journey_01", "strengths_weaknesses_01",
         "teamwork_culture_fit_01", "career_goals_01"]

# 1. Direct, concrete answers, most with a reason or a result, and no fillers.
_STRONG = {
    "self_introduction_01": (
        "I am a backend developer with five years of experience, mostly building payment and "
        "billing services in Python. Recently I led a small team of three that moved our "
        "invoicing system to a faster design."),
    "career_journey_01": (
        "I started at a small startup where I fixed bugs and learned how production systems "
        "behave. After two years I moved to a larger company because I wanted to work on bigger "
        "systems. There I built the billing service, and as a result our invoice errors dropped "
        "by about forty percent."),
    "strengths_weaknesses_01": (
        "My strongest point is breaking a big problem into small steps. For example, when our "
        "reports were taking ten minutes, I measured each stage first, then fixed the slowest "
        "one, and the reports ran in under a minute."),
    "teamwork_culture_fit_01": (
        "Last year three of us shipped a payments feature in six weeks. I handled the testing so "
        "that releases stayed safe, and we agreed on a short daily check-in. Overall it taught me "
        "that clear handovers save more time than extra meetings."),
    "career_goals_01": (
        "In three to five years I would like to lead a team that owns a core product. This role "
        "would help me get there because it gives me real ownership of the billing platform."),
}

# 2. Sample 1 with three sentences in phrasings that are normal in Indian
# English. Everything else is word for word the same.
_SAME_CONTENT_OTHER_ENGLISH = {
    **_STRONG,
    "self_introduction_01": (
        "Myself Rahul, and I am having five years of experience as a backend developer, mostly "
        "building payment and billing services in Python. Recently I led a small team of three "
        "that moved our invoicing system to a faster design."),
    "strengths_weaknesses_01": (
        "My strongest point is breaking a big problem into small steps. For example, when our "
        "reports were taking ten minutes, I measured each stage first and discuss about it with "
        "the team, then fixed the slowest one, and the reports ran in under a minute."),
    "teamwork_culture_fit_01": (
        "Since last year three of us shipped a payments feature in six weeks. I handled the "
        "testing so that releases stayed safe, and we agreed on a short daily check-in. Overall "
        "it taught me that clear handovers save more time than extra meetings."),
}

# 3. Understandable, a handful of fillers and a "not sure", little explanation and no results.
_AVERAGE = {
    "self_introduction_01": (
        "So I am a developer, um, I have around five years experience. I work mostly on "
        "backend, Python and, you know, some databases."),
    "career_journey_01": (
        "I started in a startup, then I moved to another company. It was a better role, um, "
        "more responsibility. I worked on, like, billing and, uh, some other things."),
    "strengths_weaknesses_01": (
        "I think my strength is that I learn quickly. I can pick up a new tool in a few days. "
        "Sometimes I am not sure about deadlines though, it depends on the project."),
    "teamwork_culture_fit_01": (
        "I worked with a team on a project. We had some problems but we, um, solved it "
        "together. I did the backend part and others did the front end."),
    "career_goals_01": (
        "I would like to grow into a senior role. Maybe lead a team later, I think this role "
        "can help me for that."),
}

# 4. Many fillers, repeated words and restarts, and vague answers.
_NEEDS_WORK = {
    "self_introduction_01": "Um, so, I am, like, a developer, you know. I I have been working, um, some years.",
    "career_journey_01": (
        "Uh, I worked in, like, many companies, you know. I mean, sorry, it was a lot of "
        "things, I am not sure about all. It depends."),
    "strengths_weaknesses_01": (
        "Um, I like, I think I am good in, uh, teamwork and stuff like that. Whatever the "
        "team needs, you know, I do."),
    "teamwork_culture_fit_01": "Uh, we did, like, a project. It was good. Everyone, um, helped. I I did my part.",
    "career_goals_01": "Um, I want to, like, grow. I am not sure, it depends on, you know, the company and all.",
}

# 5. Correct answers, but only two to four words each.
_TOO_SHORT = {
    "self_introduction_01": "I am a developer.",
    "career_journey_01": "Five years in backend.",
    "strengths_weaknesses_01": "Problem solving.",
    "teamwork_culture_fit_01": "Yes, I like teams.",
    "career_goals_01": "Senior role.",
}

SAMPLE_INTERVIEWS = [
    {"name": "1. Clear and organized",
     "about": "Direct, concrete answers, most with a reason or a result, and no fillers.",
     "answers": _STRONG},
    {"name": "2. The same content in other English",
     "about": "Sample 1 with three sentences in phrasings that are normal in Indian English.",
     "answers": _SAME_CONTENT_OTHER_ENGLISH},
    {"name": "3. Average",
     "about": "Understandable, a handful of fillers and a \"not sure\", little explanation and no results.",
     "answers": _AVERAGE},
    {"name": "4. Needs work",
     "about": "Many fillers, repeated words and restarts, and vague answers.",
     "answers": _NEEDS_WORK},
    {"name": "5. Too little said",
     "about": "Five correct answers of two to four words each.",
     "answers": _TOO_SHORT},
]


def run_sample(sample):
    """Runs one sample through the Day 33 interview state and scores it."""
    bank = build_hr_question_bank("Software Engineer", "experienced", "technical", job_id="sde_ii")
    questions = bank["questions"]
    state = new_interview_state(questions, "demo_" + sample["name"][0], "demo_candidate", "sde_ii")
    by_slot = {q["slot"]: q for q in questions}
    for slot in ASKED:
        record_response(state, by_slot[slot], sample["answers"][slot])
    # A duration answer is recorded too, to show it is left out of the score.
    record_response(state, by_slot["availability_commitment_01"], "two months")
    return score_interview(state, questions)


def format_result(result):
    """The result as the plain text shown in COMMUNICATION_SCORE_SAMPLES.md."""
    if result["score"] is None:
        return f"score: none ({result['reason']})"
    evidence = result["evidence"]
    lines = [f"score: {result['score']}/100  label: {result['label']}  "
             f"reliability: {result['reliability']}  "
             f"({evidence['words_scored']} words in {evidence['answers_scored']} answers)"]
    for name, d in result["dimensions"].items():
        if d["used"]:
            score = f"{d['score']:>5.1f}"
            weight = f"{d['effective_weight']:.1f}%"
        else:
            score = "not judged"
            weight = "   0%"
        lines.append(f"  {name:<10} {score}  weight {weight}  {d['reasons'][0]}")
    return "\n".join(lines)


def main():
    for sample in SAMPLE_INTERVIEWS:
        print(f"\n=== {sample['name']} ===")
        print(sample["about"])
        print(format_result(run_sample(sample)))


if __name__ == "__main__":
    main()