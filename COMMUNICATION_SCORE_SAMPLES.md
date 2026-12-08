# Communication Score: Sample Outputs (Day 35)

Five sample interviews run through the real code. Each one is five answers to the
Day 33 HR questions for a Software Engineer role (experienced, technical), read
through the Day 33 interview state and then scored by
`interview_ai/communication_score.py`. Run it yourself with
`python communication_demo.py`; the output is the same every time.

**The answers are written by the developer.** They are made-up examples to show how
the score behaves. They are not real interviews, they were not recorded from
anyone, and this is not a test of accuracy. How the score is worked out is in
`COMMUNICATION_SCORING_FORMULA.md`.

---

## 1. The scores at a glance

| Sample | Score | Label | Reliability | Words |
|---|---|---|---|---|
| 1. Clear and organized | 89 | strong | ok | 199 |
| 2. The same content in other English | 89 | strong | ok | 211 |
| 3. Average | 75 | adequate | low | 128 |
| 4. Needs work | 48 | needs_work | low | 79 |
| 5. Too little said | none | none | none | 15 |

Reliability is `ok` from 150 words and `low` from 60 to 149. Under 60 words there is
no score. Samples 3 and 4 are `low` because five short answers are not much speech.

---

## 2. Sample 1: clear and organized

Direct, concrete answers, most with a reason or a result, and no fillers.

> **Self-introduction.** I am a backend developer with five years of experience, mostly building payment and billing services in Python. Recently I led a small team of three that moved our invoicing system to a faster design.
>
> **Career journey.** I started at a small startup where I fixed bugs and learned how production systems behave. After two years I moved to a larger company because I wanted to work on bigger systems. There I built the billing service, and as a result our invoice errors dropped by about forty percent.
>
> **Strengths.** My strongest point is breaking a big problem into small steps. For example, when our reports were taking ten minutes, I measured each stage first, then fixed the slowest one, and the reports ran in under a minute.
>
> **Teamwork.** Last year three of us shipped a payments feature in six weeks. I handled the testing so that releases stayed safe, and we agreed on a short daily check-in. Overall it taught me that clear handovers save more time than extra meetings.
>
> **Career goals.** In three to five years I would like to lead a team that owns a core product. This role would help me get there because it gives me real ownership of the billing platform.

```
score: 89/100  label: strong  reliability: ok  (199 words in 5 answers)
  fluency    100.0  weight 25.0%  no repeated words, restarts or broken-off sentences found
  clarity     80.0  weight 25.0%  40% of 5 long answers said why or how; 80% gave something concrete; sentences averaged 16.6 words
  fillers    100.0  weight 15.0%  no filler words found
  structure   60.0  weight 15.0%  of 5 long answers: 5 gave support, 1 used a sequence or contrast, 2 said how it ended
  grammar    100.0  weight 10.0%  no clear grammar errors found (the check is small, see the gaps)
  vocabulary 100.0  weight 10.0%  134 different words in 199; MATTR 0.944
```

Even this answer set does not get 100. Only 2 of its 5 answers say how things ended,
and 2 of 5 say why, so clarity and structure are held back. That is the rule
working as written, not a fault in the answers.

---

## 3. Sample 2: the same content in other English

Sample 1 with three sentences changed to phrasings that are normal in Indian
English: "Myself Rahul, and I am having five years of experience", "...and discuss
about it with the team", "Since last year three of us shipped...". Everything else is
word for word the same.

```
score: 89/100  label: strong  reliability: ok  (211 words in 5 answers)
  fluency    100.0  weight 25.0%  no repeated words, restarts or broken-off sentences found
  clarity     80.0  weight 25.0%  40% of 5 long answers said why or how; 80% gave something concrete; sentences averaged 17.6 words
  fillers    100.0  weight 15.0%  no filler words found
  structure   60.0  weight 15.0%  of 5 long answers: 5 gave support, 1 used a sequence or contrast, 2 said how it ended
  grammar    100.0  weight 10.0%  no clear grammar errors found (the check is small, see the gaps)
  vocabulary 100.0  weight 10.0%  139 different words in 211; MATTR 0.942
```

The score is the same as Sample 1. The grammar check does not mark these phrasings
as errors, and no other measure looks at them. This is the safeguard that keeps the
score from scoring the variety of English. It shows the guard works on these three
phrasings; it does not show the score is free of bias in general.

---

## 4. Sample 3: average

Understandable, a handful of fillers and a "not sure", little explanation and no results.

> **Self-introduction.** So I am a developer, um, I have around five years experience. I work mostly on backend, Python and, you know, some databases.
>
> **Career journey.** I started in a startup, then I moved to another company. It was a better role, um, more responsibility. I worked on, like, billing and, uh, some other things.
>
> **Strengths.** I think my strength is that I learn quickly. I can pick up a new tool in a few days. Sometimes I am not sure about deadlines though, it depends on the project.
>
> **Teamwork.** I worked with a team on a project. We had some problems but we, um, solved it together. I did the backend part and others did the front end.
>
> **Career goals.** I would like to grow into a senior role. Maybe lead a team later, I think this role can help me for that.

```
score: 75/100  label: adequate  reliability: low  (128 words in 5 answers)
  fluency    100.0  weight 25.0%  no repeated words, restarts or broken-off sentences found
  clarity     56.9  weight 25.0%  0% of 3 long answers said why or how; 67% gave something concrete; sentences averaged 9.8 words; 2 unclear phrases such as "not sure"
  fillers     62.4  weight 15.0%  6 filler words in 137 words (4.38 per 100): like x1, uh x1, um x3, you know x1
  structure   40.0  weight 15.0%  of 3 long answers: 2 gave support, 2 used a sequence or contrast, 0 said how it ended
  grammar    100.0  weight 10.0%  no clear grammar errors found (the check is small, see the gaps)
  vocabulary 100.0  weight 10.0%  82 different words in 128; MATTR 0.887
```

Only 3 of the 5 answers reach 25 words, so clarity and structure are judged on those
3. Note that "So I am a developer" is not counted as a filler: there is no comma after
the "So".

---

## 5. Sample 4: needs work

Many fillers, repeated words and restarts, and vague answers.

> **Self-introduction.** Um, so, I am, like, a developer, you know. I I have been working, um, some years.
>
> **Career journey.** Uh, I worked in, like, many companies, you know. I mean, sorry, it was a lot of things, I am not sure about all. It depends.
>
> **Strengths.** Um, I like, I think I am good in, uh, teamwork and stuff like that. Whatever the team needs, you know, I do.
>
> **Teamwork.** Uh, we did, like, a project. It was good. Everyone, um, helped. I I did my part.
>
> **Career goals.** Um, I want to, like, grow. I am not sure, it depends on, you know, the company and all.

```
score: 48/100  label: needs_work  reliability: low  (79 words in 5 answers)
  fluency     57.6  weight 29.4%  2 repeated words (1.96 per 100); 2 restarts such as "I mean" (1.96 per 100); 1 of 7 sentences were broken off
  clarity     26.2  weight 29.4%  sentences averaged 6.1 words; 6 unclear phrases such as "not sure"
  fillers      0.0  weight 17.6%  18 filler words in 102 words (17.65 per 100): like x5, so x1, uh x3, um x5, you know x4
  structure  not judged  weight    0%  no answer was long enough (25 words) to judge its structure
  grammar    100.0  weight 11.8%  no clear grammar errors found (the check is small, see the gaps)
  vocabulary 100.0  weight 11.8%  48 different words in 79; MATTR 0.852
```

Structure could not be judged, so it is left out and the other weights are scaled up
(fluency counts for 29.4% instead of 25%). It is not counted as a zero. Grammar and
vocabulary still give this sample 100, which shows how little they separate
candidates (see the gaps). One count to look at: the "like" in "Um, I like, I think"
is counted as a filler because a comma follows it, though here it may be the verb.
The comma rule is a guess at spoken-English habit, not a reading of meaning.

---

## 6. Sample 5: too little said

Five correct answers of two to four words each: "I am a developer.", "Five years
in backend.", "Problem solving.", "Yes, I like teams." and "Senior role."

```
score: none (not enough speech to judge fairly: 15 words, at least 60 needed)
```

No score is given, instead of a low one. These answers are not poor communication;
they are just too short to judge. The "how soon could you join" answer ("two months") was
also given to the interview, and is left out of the count because it is a fact, not speech.

---

## 7. One full result

The score is returned as plain data. This is Sample 3 (the long `details` and
`reasons` of the other dimensions are left out here):

```json
{
  "score": 75,
  "label": "adequate",
  "reliability": "low",
  "reason": null,
  "dimensions": {
    "fillers": {
      "score": 62.4,
      "weight": 15,
      "effective_weight": 15.0,
      "used": true,
      "details": {
        "count": 6,
        "by_word": {"um": 3, "you know": 1, "uh": 1, "like": 1},
        "word_count": 137,
        "rate_per_100": 4.38
      },
      "reasons": ["6 filler words in 137 words (4.38 per 100): like x1, uh x1, um x3, you know x1"]
    }
  },
  "evidence": {"answers_scored": 5, "words_scored": 128},
  "not_measured": ["speech pace", "tone of voice", "pronunciation and accent",
                   "confidence level", "response relevance"]
}
```

`not_measured` is part of every result, so a reader of a score is always told what it
does not cover.

---

## 8. What these samples do not show

- They are hand-written, so they show the rules working, not how real candidates
  talk. Real speech will have more variety, and a speech recognizer will change the
  text before it reaches the score.
- The five samples were chosen to show the score's behaviour. They are not a
  sample of anything and they do not validate the weights.
- Four of the six dimensions sit at 100 for clean text (the samples show this), so
  the spread between a good and an average candidate comes mostly from clarity and
  structure.