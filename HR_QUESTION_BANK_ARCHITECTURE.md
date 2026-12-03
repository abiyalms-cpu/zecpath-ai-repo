# HR Question Bank: Architecture (Day 33)

How the HR interview's questions are organised, how the right ones are picked
for a candidate and a role, and how to change them. The interview itself
(phases, state, follow-ups) is in `HR_INTERVIEW_FLOW_DESIGN.md`.

Code: `interview_ai/hr_categories.py`, `interview_ai/hr_question_templates.py`,
`interview_ai/hr_question_builder.py`. Tests: `tests/test_hr_interview.py`.

---

## 1. The idea: slots and variants

The bank is not one fixed list. It is **11 slots**. A slot is one thing the
interview wants to find out ("how do they work with others?"). Each slot has one
or more **variants**: the same question worded for a kind of candidate or role.

```
slot  --->  variant (default)
      --->  variant (fresher)
      --->  variant (experienced)
      --->  variant (technical)
      --->  variant (non_technical)
```

A variant can be tied to a **level** (fresher or experienced, about the
candidate) and a **role type** (technical or non_technical, about the job). The
builder takes the most specific variant that fits. A variant that names both
beats one that names one, which beats the default. A slot with no fitting variant
or two equally specific ones is an error, so a mistake in the templates cannot
slip through quietly. Every slot must have a default variant (a test checks it).

Why slots, not four separate lists: every interview, for every candidate and role,
has the same 11 questions in the same order. Only the wording moves. That keeps
answers to the same slot comparable between candidates, and a new variant is one
line instead of a new bank.

---

## 2. The slots

| Slot | Category | Phase | Varies by | Follow-up |
|---|---|---|---|---|
| `self_introduction_01` | Self-introduction | Introduction | level | none |
| `career_journey_01` | Career journey | Core HR | level | yes |
| `strengths_weaknesses_01` | Strengths & weaknesses | Core HR | (same for all) | yes |
| `strengths_weaknesses_02` | Strengths & weaknesses | Core HR | (same for all) | yes |
| `teamwork_culture_fit_01` | Teamwork & culture fit | Core HR | role type | yes |
| `teamwork_culture_fit_02` | Teamwork & culture fit | Core HR | (same for all) | yes |
| `career_goals_01` | Career goals | Core HR | level | yes |
| `availability_commitment_01` | Availability & commitment | Core HR | (same for all) | none |
| `availability_commitment_02` | Availability & commitment | Core HR | (same for all) | none |
| `role_fit_01` | Role-specific questions | Role-based evaluation | (same for all) | yes |
| `role_fit_02` | Role-specific questions | Role-based evaluation | role type | yes |

5 of the 11 slots change with the candidate or the role. The other 6 read the same
for everyone. The 11 slots have 20 variants between them.

---

## 3. What one question looks like

Each question in a built bank is a plain dict:

| Field | Meaning |
|---|---|
| `id` | `hr_<job id>_<slot>`, for example `hr_sde_ii_career_journey_01`. The id names the slot, so the same slot has the same id for every candidate on that job |
| `slot`, `category`, `phase` | Where the question sits in the design |
| `text` | The wording, with the role title filled in |
| `expected_answer_type` | `free_text`, or `duration` for "how soon could you join" so the Day 24 reader can parse it |
| `follow_up` | `{"allowed": true/false, "prompt": "..."}` |
| `variant` | Which conditions the chosen wording matched, for example `{"level": "fresher", "role_type": null}`, so an audit can see why a candidate was asked this |
| `language` | `en` |

The bank itself carries `job_id`, `role_title`, `level` and `role_type` beside the list.

---

## 4. How the level and the role type are decided

**Level** is about the candidate. It comes from the total months of experience on
the resume (`data/experience/`). Under 12 months is a **fresher**, otherwise
**experienced**. If the resume gives no figure, the level is unknown and the
builder refuses, so the caller has to choose; a missing figure is not treated as zero.

The 12 months is a starting value, backed by what is in the repo: of the 33 resume
files, the freshers have 0 to 4 months and everyone else has 34 or more, so any cut-off
in that gap splits them the same way. It has not been tried on a wider set of resumes.

**Role type** is about the job. It reuses the job-to-profile map from the ATS scoring
(`scoring_engine/weight_profiles.py`). A job scored with the technical profile is
**technical**; the other known jobs are **non-technical**. A job not in the map gives
no answer and the caller chooses.

| Job | Role type |
|---|---|
| `sde_ii`, `software_developer`, `mechanical_engineer` | technical |
| `hr_manager`, `financial_analyst`, `digital_marketing`, `sales_executive`, `customer_support` | non-technical |

The two are independent: level follows the person, role type follows the job.

---

## 5. A real example

The same job (`sde_ii`, Software Engineer), two real candidates from the repo:

| | Abiyal M S (resume: 0 months) | Rohan Mehta (resume: 64 months) |
|---|---|---|
| Level | fresher | experienced |
| Role type | technical | technical |
| Self-introduction | "...telling me a little about yourself, your education and what you have been working on recently?" | "...about yourself and what you do in your current or most recent role?" |
| Career journey | "Tell me about your studies so far, and any projects, internships or training you are proud of." | "Walk me through your career so far, and what led you to move from one role to the next." |
| Career goals | "What would you like to learn in your first couple of years of work, and where would you like that to lead?" | "Where would you like to be in three to five years, and how would this role help you get there?" |
| Teamwork | "Tell me about a time you worked with others on a project, and what part you played." | (same) |
| Role question 2 | "How do you keep your skills up to date in your field?" | (same) |

And the same fresher on a non-technical job (Sales Executive) gets, for the
teamwork slot, "Tell me about a time you worked with a team, a customer or a client
to reach a goal, and what part you played.", and for the last slot, "What do you
think would be the hardest part of working as a Sales Executive, and how would you
handle it?"

---

## 6. How it differs from the screening question bank (Day 21 to 23)

| | Screening bank | HR bank |
|---|---|---|
| Purpose | Resume facts and logistics: education, experience, skills, location, salary, notice period | The person: journey, strengths, teamwork, goals, commitment, fit |
| Built from | One template list filled with the job's own data | 11 slots, each with variants for level and role type |
| Varies by | Job only | Candidate level and job type |
| Answers | Mostly parsed into values (a number, a salary) | Mostly free text |
| Stored as | `data/screening_questions/<job>_questions.json` | Built on demand, not saved to files |

The HR bank is not saved as files because it depends on the candidate as well as the job
(`hr_question_builder.py` builds it when an interview starts). It is cheap to build and a
saved copy could go out of date.

---

## 7. Fairness

The questions stay on work, study and availability. They do not ask about age, marital
status, children, religion, caste or health, in line with the PRD's bias-reduced goal
(Phase 2). A test checks every wording in every combination for those topics, and it was
confirmed to fail when a question about marital status and age was put in.

---

## 8. How to change it

| To do this | Change |
|---|---|
| Reword a question | Edit the text of its variant in `hr_question_templates.py` |
| Make a slot read differently for freshers or technical roles | Add a variant with `level=` or `role_type=` |
| Add a question | Add a slot in category order with a default variant; the tests will tell you what else must follow (the bank length, the phases) |
| Add a job | Add it to `JD_PROFILE_MAP` (Day 13), or pass `role_type` yourself |
| Move the fresher cut-off | `LEVEL_CUTOFF_MONTHS` in `hr_question_builder.py` |

---

## 9. Honest gaps

- The wording has been read by the developer only. No recruiter or candidate has tried it.
- Four slots have a default variant that is never chosen today (self-introduction,
  career journey, career goals and teamwork 1), because both levels or both role types
  have their own wording. The defaults are a safety net the tests require.
- Two levels and two role types are all there is. A career-changer or a mixed
  technical and business role is put in one group by a simple rule.
- The "technical" variants are still HR-style questions. Technical questions belong to
  PRD Phase 37 to 40.
- English only (PRD Phase 4 wants Hindi, Malayalam and Tamil as well).
- The question ids carry the job but not the level, so two candidates on the same job share
  ids. The `variant` field and the bank's `level` say which wording was used.