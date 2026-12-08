import copy
import inspect
import json

import pytest

import communication_demo
import interview_ai.communication_score as score_module
from interview_ai.communication_metrics import (
    count_fillers, count_repeats, count_restarts, find_grammar_errors, mattr, measure_clarity,
    measure_fillers, measure_fluency, measure_grammar, measure_structure, measure_vocabulary,
    sentence_length_score, split_sentences, structure_of, words_of,
)
from interview_ai.communication_score import (
    ADEQUATE_FROM, BIAS_SAFEGUARDS, MIN_WORDS_TO_SCORE, NOT_MEASURED, RELIABLE_WORDS, STRONG_FROM,
    WEIGHTS, answers_from_interview_state, score_communication, score_interview,
)
from interview_ai.hr_follow_up_engine import ask_follow_up, record_follow_up_reply, start_adaptive_tracking
from interview_ai.hr_interview_state import (
    new_interview_state, record_follow_up_response, record_response, start_follow_up,
)
from interview_ai.hr_question_builder import build_hr_question_bank


def A(text):
    """One answer in the shape the interview state stores."""
    return {"raw_text": text, "normalized_text": text}


def _filler_text(words):
    """About `words` words of plain speech with no fillers, as one answer."""
    base = "I handled the testing and the release for the payments team"
    out = []
    while len(out) < words:
        out.extend(base.split())
    return " ".join(out[:words]) + "."


def _short_answers(words, each=12):
    """`words` words spread over answers under 25 words each, so no answer is
    judged on clarity or structure."""
    answers = []
    left = words
    while left > 0:
        n = min(each, left)
        answers.append(A(" ".join(f"word{i}x" for i in range(n)) + "."))
        left -= n
    return answers


SAMPLES = {s["name"][0]: s for s in communication_demo.SAMPLE_INTERVIEWS}


def _sample_answers(key):
    return [A(t) for t in SAMPLES[key]["answers"].values()]


# ---------- the weights and the formula ----------

def test_the_weights_are_pinned():
    assert WEIGHTS == {"fluency": 25, "clarity": 25, "fillers": 15, "structure": 15,
                       "grammar": 10, "vocabulary": 10}
    assert sum(WEIGHTS.values()) == 100


def test_the_thresholds_are_pinned():
    assert (MIN_WORDS_TO_SCORE, RELIABLE_WORDS, STRONG_FROM, ADEQUATE_FROM) == (60, 150, 80, 60)


def test_the_score_is_the_weighted_average_of_the_dimensions():
    result = _run("3")
    dims = result["dimensions"]
    expected = sum(d["weight"] * d["score"] for d in dims.values()) / 100
    assert result["score"] == round(expected)


def _run(key):
    return communication_demo.run_sample(SAMPLES[key])


def test_a_dimension_that_cannot_be_judged_is_left_out_and_the_weights_scale_up():
    result = _run("4")
    structure = result["dimensions"]["structure"]
    assert structure["score"] is None and structure["used"] is False and structure["effective_weight"] == 0
    used = [d for d in result["dimensions"].values() if d["used"]]
    assert sum(d["effective_weight"] for d in used) == pytest.approx(100, abs=0.2)
    fluency = result["dimensions"]["fluency"]
    assert fluency["effective_weight"] == pytest.approx(25 * 100 / 85, abs=0.05)
    expected = sum(d["weight"] * d["score"] for d in used) / sum(d["weight"] for d in used)
    assert result["score"] == round(expected)


def test_a_dimension_left_out_is_not_counted_as_zero():
    result = _run("4")
    used = [d for d in result["dimensions"].values() if d["used"]]
    as_zero = sum(d["weight"] * d["score"] for d in used) / 100
    assert result["score"] > round(as_zero)


def test_worked_examples_in_the_formula_note():
    assert _run("3")["score"] == 75
    assert _run("4")["score"] == 48


# ---------- the evidence gate and reliability ----------

def test_under_60_words_gives_no_score_and_a_reason():
    result = score_communication(_short_answers(59))
    assert result["score"] is None and result["label"] is None and result["reliability"] is None
    assert "not enough speech to judge fairly" in result["reason"]
    assert result["evidence"]["words_scored"] == 59


def test_60_words_gets_a_score_with_low_reliability():
    result = score_communication(_short_answers(60))
    assert result["score"] is not None and result["reliability"] == "low" and result["reason"] is None


def test_149_words_is_low_and_150_is_ok():
    assert score_communication(_short_answers(149))["reliability"] == "low"
    assert score_communication(_short_answers(150))["reliability"] == "ok"


def test_no_answers_at_all_gives_no_score():
    result = score_communication([])
    assert result["score"] is None and result["evidence"] == {"answers_scored": 0, "words_scored": 0}


def test_filler_words_do_not_count_towards_the_minimum_speech():
    answers = [{"raw_text": "um uh um " * 30 + "I built it.", "normalized_text": "I built it."}]
    assert score_communication(answers)["score"] is None


def test_every_result_says_what_it_does_not_measure():
    for result in (score_communication([]), score_communication(_sample_answers("1"))):
        assert result["not_measured"] == NOT_MEASURED
    assert "speech pace" in NOT_MEASURED and "pronunciation and accent" in NOT_MEASURED


# ---------- labels ----------

def test_label_lines():
    assert score_module._label(80) == "strong" and score_module._label(79) == "adequate"
    assert score_module._label(60) == "adequate" and score_module._label(59) == "needs_work"


def test_the_samples_cover_all_three_labels():
    labels = {_run(k)["label"] for k in "1234"}
    assert labels == {"strong", "adequate", "needs_work"}


# ---------- fillers ----------

def test_strict_fillers_always_count():
    assert count_fillers("Um, I built it, you know, and uh it worked") == {"um": 1, "you know": 1, "uh": 1}


def test_like_and_so_count_only_when_set_off_by_commas():
    assert count_fillers("I like Python and so that we could ship") == {}
    assert count_fillers("I was, like, building an app, so, it worked") == {"like": 1, "so": 1}
    assert count_fillers("It was actually, basically fine") == {"actually": 1, "basically": 1}
    assert count_fillers("It was basically fine and actually good") == {}
    assert count_fillers("I built it, actually and it ran") == {"actually": 1}


def test_filler_rate_is_per_100_words():
    result = measure_fillers([A("um " + "word " * 98 + "end")])
    assert result["count"] == 1 and result["word_count"] == 100 and result["rate_per_100"] == 1.0


def test_fillers_are_counted_in_the_raw_text_not_the_cleaned_text():
    answer = {"raw_text": "Um, I built it", "normalized_text": "I built it"}
    assert measure_fillers([answer])["count"] == 1


def test_filler_score_bands():
    one_per_100 = [A("um " + "word " * 98 + "end")]
    assert score_module._fillers(one_per_100)[0] == 100.0
    ten_per_100 = [A("um " * 10 + "word " * 89 + "end")]
    assert score_module._fillers(ten_per_100)[0] == 0.0
    five_and_half = [A("um " * 5 + "word " * 94 + "end")]
    assert 40 < score_module._fillers(five_and_half)[0] < 60


# ---------- fluency ----------

def test_repeated_words_are_counted_but_had_had_and_that_that_are_not():
    assert count_repeats("I I went to the the office") == 2
    assert count_repeats("He had had enough and knew that that was true") == 0


def test_a_repeated_filler_is_a_filler_not_a_repeat():
    assert count_repeats("um um I went") == 0


def test_restarts_are_counted():
    assert count_restarts("I mean, sorry, no wait, it was a team") == 3
    assert count_restarts("It was a clear plan") == 0


def test_broken_off_sentences_are_counted_only_with_three_or_more_sentences():
    two = measure_fluency([A("I went. It was good.")])
    assert two["fragment_share"] is None and two["fragments"] == 0
    three = measure_fluency([A("I built the billing service for the team. It was. Good.")])
    assert three["sentences_checked"] == 3 and three["fragments"] == 2


def test_fluency_is_not_judged_by_sentences_when_there_is_no_punctuation():
    result = measure_fluency([A("i built the billing service and then we shipped it to the customers")])
    assert result["fragment_share"] is None and result["sentences_checked"] == 0
    assert split_sentences("no punctuation here at all") is None


def test_fluency_score_formula():
    text = "I I went and I mean we shipped it. " + "We shipped the payment service to our users. " * 3
    answers = [A(text)]
    d = measure_fluency(answers)
    expected = 100 - 10 * d["repeat_rate"] - 8 * d["restart_rate"]
    assert score_module._fluency(answers)[0] == round(expected, 1)


# ---------- grammar ----------

def test_the_three_grammar_rules_find_clear_errors():
    assert find_grammar_errors("They was late")
    assert find_grammar_errors("He have finished")
    assert find_grammar_errors("I didn't went there")
    assert find_grammar_errors("It is more better now")


def test_correct_inversions_and_ordinary_english_are_not_errors():
    for ok in ["Would he have gone", "I have finished the work", "She has a plan", "It is better now",
               "They were late", "I did not go"]:
        assert find_grammar_errors(ok) == [], ok


def test_indian_english_constructions_are_not_errors():
    for phrase in ["Myself Rahul and I am having five years of experience", "We discuss about it",
                   "I am here since three years", "Please revert back soon", "Do the needful",
                   "We will prepone the meeting", "He is my cousin brother"]:
        assert find_grammar_errors(phrase) == [], phrase


def test_grammar_score_bands():
    clean = [A("I built the billing service and shipped it on time with the team.")]
    assert score_module._grammar(clean)[0] == 100.0
    bad = [A("They was late. We is ready. He have gone. They was here. We is back. It are fine.")]
    assert score_module._grammar(bad)[0] == 0.0
    assert measure_grammar(bad)["errors"] == 6


def test_grammar_score_is_a_straight_line_between_the_bands():
    # 3 errors in 100 words is half way between 0 and 6 per 100
    text = "They was late. We is ready. He have gone. " + "word " * 88 + "end."
    answers = [A(text)]
    assert measure_grammar(answers)["rate_per_100"] == pytest.approx(3.0, abs=0.1)
    assert score_module._grammar(answers)[0] == pytest.approx(50, abs=2)


# ---------- vocabulary ----------

def test_mattr_is_none_under_its_window():
    assert mattr(["a"] * 19) is None
    assert mattr(["a"] * 20) == pytest.approx(0.05)


def test_mattr_does_not_fall_just_because_the_speaker_said_more():
    cycle = [f"w{i}" for i in range(30)]
    short = mattr(cycle)
    long_ = mattr(cycle * 4)
    assert short == long_ == 1.0
    assert len(set(cycle * 4)) / len(cycle * 4) == 0.25   # a plain type-token ratio would have fallen


def test_measure_vocabulary_is_fair_to_length():
    pool = [f"w{i}" for i in range(60)]
    short = measure_vocabulary([A(" ".join(pool[:45]))])
    long_ = measure_vocabulary([A(" ".join(pool))])
    assert short["mattr"] == long_["mattr"] == 1.0
    plain_ttr_short = short["distinct_words"] / short["word_count"]
    assert plain_ttr_short == 1.0


def test_vocabulary_is_not_judged_under_40_words():
    result = measure_vocabulary([A(" ".join(f"w{i}" for i in range(39)))])
    assert result["mattr"] is None
    assert score_module._vocabulary([A("one two three")])[0] is None


def test_vocabulary_score_bands():
    low = [A("word " * 60)]
    assert score_module._vocabulary(low)[0] == 0.0
    high = [A(" ".join(f"w{i}" for i in range(60)))]
    assert score_module._vocabulary(high)[0] == 100.0


def test_vocabulary_score_is_a_straight_line_between_the_bands():
    # a window of 20 words with 14 different ones: MATTR 0.70, half way from 0.55 to 0.85
    tokens = [f"w{i}" for i in range(14)] + ["w0"] * 6
    answers = [A(" ".join(tokens * 3))]
    value = measure_vocabulary(answers)["mattr"]
    assert 0.6 < value < 0.8
    assert score_module._vocabulary(answers)[0] == pytest.approx((value - 0.55) / 0.30 * 100, abs=0.2)


# ---------- clarity ----------

def test_sentence_length_score():
    assert sentence_length_score(None) is None
    assert sentence_length_score(4) == 0 and sentence_length_score(6) == 50
    assert sentence_length_score(8) == 100 and sentence_length_score(25) == 100
    assert sentence_length_score(35) == 50 and sentence_length_score(45) == 0 and sentence_length_score(60) == 0


def test_clarity_judges_only_long_answers_for_explains_and_detail():
    short = measure_clarity([A("Two months.")])
    assert short["explains"] is None and short["detail"] is None and short["long_answers"] == 0


def test_clarity_explains_and_detail():
    long_text = ("I built the invoicing service in Python because the old one was slow, and we cut "
                 "the run time from 10 minutes to 1 minute for all of our 40 customers.")
    result = measure_clarity([A(long_text), A("I like teams. It was fine.")])
    assert result["long_answers"] == 1 and result["explains"] == 100.0 and result["detail"] == 100.0


def test_unclear_phrases_lower_directness():
    result = measure_clarity([A("I am not sure about that. It depends.")])
    assert result["unclear_phrases"] == 2 and result["directness"] < 100


def test_clarity_score_is_the_mean_of_the_parts_that_exist():
    answers = [A("It is fine. I think so.")]
    d = measure_clarity(answers)
    parts = [p for p in (d["explains"], d["detail"], d["sentences"], d["directness"]) if p is not None]
    assert len(parts) == 2
    assert score_module._clarity(answers)[0] == round(sum(parts) / len(parts), 1)


def test_a_text_without_punctuation_is_not_judged_on_sentences():
    d = measure_clarity([A("i built the billing service and then we shipped it")])
    assert d["sentences"] is None and d["mean_sentence_words"] is None


# ---------- structure ----------

def test_structure_points():
    full = ("First I measured each stage of the reports because they were slow, then I fixed the "
            "slowest one, and as a result they ran in under a minute.")
    assert structure_of(full) == {"score": 100, "support": True, "sequence": True, "outcome": True}
    assert structure_of("Maybe something will come of it and we will see what the future brings us all")["score"] == 0


def test_structure_is_judged_on_long_answers_only():
    result = measure_structure([A("As a result it worked."), A("Yes.")])
    assert result["score"] is None and result["answers_judged"] == 0


def test_structure_averages_the_long_answers():
    full = ("First I measured each stage of the reports because they were slow, then I fixed the "
            "slowest one, and as a result they ran in under a minute.")
    empty = ("Maybe something will come of it and we will see what the future brings us all around "
             "here in the long run when everyone has had a chance to think")
    result = measure_structure([A(full), A(empty)])
    assert result["answers_judged"] == 2 and result["score"] == 50.0


# ---------- the safeguards ----------

def test_there_are_seven_safeguards():
    assert len(BIAS_SAFEGUARDS) == 7 and all(isinstance(s, str) and s for s in BIAS_SAFEGUARDS)


def test_a_long_answer_is_not_rewarded_for_being_long_a_rate_not_a_count():
    one = _filler_text(100)
    one_filler = "um " + one
    double = one_filler + " " + one_filler
    r1 = measure_fillers([A(one_filler)])["rate_per_100"]
    r2 = measure_fillers([A(double)])["rate_per_100"]
    assert r2 == pytest.approx(r1, abs=0.1)


def test_the_same_content_in_other_english_gets_the_same_score():
    assert score_communication(_sample_answers("1"))["score"] == score_communication(_sample_answers("2"))["score"]


def test_the_score_code_never_refers_to_the_candidate_or_the_job():
    for module in (score_module, __import__("interview_ai.communication_metrics", fromlist=["x"])):
        source = inspect.getsource(module)
        code = "\n".join(line for line in source.splitlines() if not line.strip().startswith("#"))
        assert "candidate_id" not in code and "job_id" not in code


def test_scoring_does_not_change_the_answers():
    answers = _sample_answers("3")
    before = copy.deepcopy(answers)
    score_communication(answers)
    assert answers == before


def test_short_answers_are_not_punished_on_clarity_or_structure():
    result = score_communication(_short_answers(80))
    assert result["dimensions"]["structure"]["used"] is False


# ---------- reading an interview ----------

def _state():
    bank = build_hr_question_bank("Software Engineer", "experienced", "technical", job_id="sde_ii")
    questions = bank["questions"]
    return questions, new_interview_state(questions, "iv1", "cand_a", "sde_ii")


def _slot(questions, slot):
    return next(q for q in questions if q["slot"] == slot)


def test_a_duration_answer_is_left_out():
    questions, state = _state()
    record_response(state, _slot(questions, "availability_commitment_01"), "two months")
    assert answers_from_interview_state(state, questions) == []


def test_silent_and_unreadable_answers_are_left_out():
    questions, state = _state()
    record_response(state, _slot(questions, "career_journey_01"), None)
    record_response(state, _slot(questions, "career_goals_01"), "#### $$$ ####")
    assert answers_from_interview_state(state, questions) == []


def test_readable_answers_come_back_in_question_order_with_both_texts():
    questions, state = _state()
    record_response(state, _slot(questions, "career_goals_01"), "Um, I want to lead a team in five years.")
    record_response(state, _slot(questions, "career_journey_01"), "I started at a startup and built billing.")
    answers = answers_from_interview_state(state, questions)
    assert len(answers) == 2 and "startup" in answers[0]["raw_text"] and "lead a team" in answers[1]["raw_text"]
    assert all(a["raw_text"] and a["normalized_text"] for a in answers)


def test_day_34_follow_up_replies_are_included():
    questions, state = _state()
    state = start_adaptive_tracking(state)
    q = _slot(questions, "career_journey_01")
    record_response(state, q, "I built a small billing app in my final year project with two friends")
    ask_follow_up(state, q)
    assert len(state["responses"][q["id"]]["follow_ups"]) == 1
    record_follow_up_reply(state, q, "I handled the database and the testing, which taught me to plan before coding.")
    answers = answers_from_interview_state(state, questions)
    assert len(answers) == 2 and "database" in answers[1]["raw_text"]


def test_a_silent_day_34_reply_is_left_out():
    questions, state = _state()
    state = start_adaptive_tracking(state)
    q = _slot(questions, "career_journey_01")
    record_response(state, q, "I built a small billing app in my final year project with two friends")
    ask_follow_up(state, q)
    record_follow_up_reply(state, q, None)
    assert len(answers_from_interview_state(state, questions)) == 1


def test_an_unreadable_day_34_reply_is_left_out_even_though_its_text_is_kept():
    questions, state = _state()
    state = start_adaptive_tracking(state)
    q = _slot(questions, "career_journey_01")
    record_response(state, q, "I built a small billing app in my final year project with two friends")
    ask_follow_up(state, q)
    record_follow_up_reply(state, q, "[inaudible]")
    entry = state["responses"][q["id"]]["follow_ups"][-1]
    assert entry["status"] == "unreadable" and entry["raw_text"]
    assert len(answers_from_interview_state(state, questions)) == 1


def test_day_33_follow_up_replies_are_included():
    questions, state = _state()
    q = _slot(questions, "career_journey_01")
    record_response(state, q, "I worked at a startup.")
    assert start_follow_up(state, q)
    record_follow_up_response(state, q, "I built the billing service for three developers.")
    answers = answers_from_interview_state(state, questions)
    assert len(answers) == 2 and "billing" in answers[1]["raw_text"]


def test_score_interview_is_the_same_for_different_candidate_ids():
    results = []
    for candidate in ("cand_a", "someone_else.docx"):
        questions, state = _state()
        state["candidate_id"] = candidate
        for slot, text in SAMPLES["1"]["answers"].items():
            record_response(state, _slot(questions, slot), text)
        results.append(score_interview(state, questions))
    assert results[0] == results[1]


def test_the_interview_state_is_not_changed_by_scoring():
    questions, state = _state()
    for slot, text in SAMPLES["3"]["answers"].items():
        record_response(state, _slot(questions, slot), text)
    before = copy.deepcopy(state)
    score_interview(state, questions)
    assert state == before


# ---------- the samples and the demo ----------

def test_the_five_samples_give_the_documented_scores():
    got = {}
    for sample in communication_demo.SAMPLE_INTERVIEWS:
        r = communication_demo.run_sample(sample)
        got[sample["name"][0]] = (r["score"], r["label"], r["reliability"], r["evidence"]["words_scored"])
    assert got == {"1": (89, "strong", "ok", 199), "2": (89, "strong", "ok", 211),
                   "3": (75, "adequate", "low", 128), "4": (48, "needs_work", "low", 79),
                   "5": (None, None, None, 15)}


def test_samples_rank_in_the_expected_order():
    scores = [communication_demo.run_sample(s)["score"] for s in communication_demo.SAMPLE_INTERVIEWS[:4]]
    assert scores[0] >= scores[1] > scores[2] > scores[3]


def test_the_demo_is_deterministic(capsys):
    communication_demo.main()
    first = capsys.readouterr().out
    communication_demo.main()
    assert capsys.readouterr().out == first and "Too little said" in first


def test_a_result_survives_json():
    result = communication_demo.run_sample(communication_demo.SAMPLE_INTERVIEWS[2])
    assert json.loads(json.dumps(result)) == result


def test_a_result_has_the_documented_shape():
    result = score_communication(_sample_answers("3"))
    assert set(result) == {"score", "label", "reliability", "reason", "dimensions", "evidence", "not_measured"}
    assert list(result["dimensions"]) == ["fluency", "clarity", "fillers", "structure", "grammar", "vocabulary"]
    for d in result["dimensions"].values():
        assert set(d) == {"score", "weight", "effective_weight", "used", "details", "reasons"}


def test_words_of_handles_non_text():
    assert words_of(None) == [] and words_of("") == [] and words_of("It's 5 years") == ["it's", "5", "years"]