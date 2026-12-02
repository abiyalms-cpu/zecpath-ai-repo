# Live Demo Output (Day 32)

This is the real, unedited output of `python screening_demo.py`, run on
2026-12-01 from the repo root. **The calls are simulated.** There is no
telephony and no speech-to-text in this repo, so what each candidate "says"
is hand-written text in `screening_demo.py`, the kind of text a speech-to-text
service would return. Every other step is the real Day 21 to 31 code: the
question banks, the readable-answer check, the next-step decision, the retry
plan, and the Day 24 to 28 report. The ATS scores come from the real resume
files in `data/`.

The output is the same every run (the demo uses a fixed clock, 2026-12-02
11:00, for the retry time).

What to look at:

- **Call 1** is a clean call. Note the follow-up on the skills question
  ("The role also needs some skills you have not mentioned").
- **Call 2** is messy: `[inaudible]`, "what do you mean", Hindi ("aath saal",
  "do mahine"), a city given instead of yes or no, a declined salary, silence.
- **Divya's report** says "claimed on the call but not on the resume: Google Ads, SEO". That is most likely a gap in the skill dictionary, not a mismatch (see `SCREENING_AI_EVALUATION_REPORT.md`).
- **Call 3** fails on a very bad line, a retry is planned for an hour later,
  and the retry call asks only the questions still missing.

```text

==============================================================================
Call 1 - a clean call  (karthik_subramaniam.docx for financial_analyst, attempt 1)
==============================================================================

AI asks [introduction]: Could you briefly introduce yourself and walk me through your professional ...
  candidate: "I'm a financial analyst with about seven years of experie..."
  system:    accept

AI asks [education]: What is your highest educational qualification, and which field was it in?
  candidate: "I did my MBA in Finance from Delhi University"
  system:    accept

AI asks [education]: Do you hold any certifications relevant to this role?
  candidate: "Yes, I completed my FRM Level 1 certification two years ago"
  system:    accept

AI asks [experience]: You're applying for the Financial Analyst position — could you walk me thro...
  candidate: "seven years"
  system:    accept

AI asks [experience]: Have you worked in a Financial Analyst role, or something close to it, befo...
  candidate: "Yes, I worked as a financial analyst for seven years at a..."
  system:    accept

AI asks [skills]: This role expects hands-on experience with Excel, Power BI, SAP FICO. Which...
  candidate: "I've worked with Excel and Power BI"
  system:    follow_up / ask_missing_skill
  AI says:   The role also needs some skills you have not mentioned. Have you used any o...
  candidate: "no, not yet"
  system:    accept

AI asks [skills]: Is there anything on that list you haven't used yet but would be confident ...
  candidate: "I haven't used SAP FICO yet but I'd pick it up quickly, I..."
  system:    accept

AI asks [location]: This role is based in Mumbai, Maharashtra. Are you currently located there,...
  candidate: "yes I'm based in Mumbai"
  system:    accept

AI asks [salary]: What are your salary expectations for this role?
  candidate: "around 15 lakhs per annum"
  system:    accept

AI asks [notice_period]: What's your current notice period, or how soon would you be available to join?
  candidate: "thirty days"
  system:    accept

------------------------------------------------------------------------------
Call finished all its questions.
Captured: 10   Not captured: 0

------------------------------------------------------------------------------
SCREENING REPORT: karthik_subramaniam.docx for Financial Analyst
  Screening score: 100/100   ATS score: 41/100   Communication: strong
  Answers: 10 of 10 usable   {'answered': 10}
  Strengths:
    - Strong overall screening score (100/100).
    - All 7 mandatory questions were answered clearly.
    - Stated experience (7 years) matches the resume (7.3 years).
    - Every skill claimed on the call is on the resume (Excel, Power BI).
    - Gave both an expected salary and a notice period.
    - Answered with little hesitation or hedging.
  Risks:
    - Required by the job but not confirmed on the call: SAP FICO.
  Missing data:  none found

==============================================================================
Call 2 - a messy call  (priya_nair.docx for sales_executive, attempt 1)
==============================================================================

AI asks [introduction]: Could you briefly introduce yourself and walk me through your professional ...
  candidate: "[inaudible]"  [line problem: unintelligible]
  system:    recover / ask_to_repeat
  AI says:   Sorry, I didn't catch that, could you say it again?
  candidate: "um, so I've been in sales for, like, around six years, mo..."
  system:    accept

AI asks [education]: What is your highest educational qualification, and which field was it in?
  candidate: "um, I have a BBA in, uh, marketing"
  system:    accept

AI asks [education]: Do you hold any certifications relevant to this role?
  candidate: (silence)
  system:    recover / gentle_check
  AI says:   Hello, are you still there? Take your time.
  candidate: (silence)
  system:    recover / re_ask
  AI says:   Sorry, let me ask that again, a little slower.
  candidate: (silence)
  system:    skip_not_captured / move_on
  AI says:   No problem, we can come back to that.

AI asks [experience]: You're applying for the Sales Executive position — could you walk me throug...
  candidate: "what do you mean by total experience?"
  system:    recover / explain_simply
  AI says:   Sure, let me put that another way.
  easier Q:  Roughly how many years have you been working, even if it is not exact?
  candidate: "mujhe aath saal ka experience hai"  [mixed language]
  system:    accept

AI asks [experience]: Have you worked in a Sales Executive role, or something close to it, before...
  candidate: "yes, so I worked as a sales executive for, um, about six ..."
  system:    accept

AI asks [skills]: This role expects hands-on experience with Negotiation, Salesforce, Zoho, C...
  candidate: "uh, I have used negotiation and, like, a bit of Salesforce"
  system:    follow_up / ask_missing_skill
  AI says:   The role also needs some skills you have not mentioned. Have you used any o...
  candidate: "no, not yet"
  system:    accept

AI asks [skills]: Is there anything on that list you haven't used yet but would be confident ...
  candidate: "I think maybe I could pick up Zoho, probably quite quickly"
  system:    accept

AI asks [location]: This role is based in Kochi, Kerala. Are you currently located there, or wo...
  candidate: "I'm in Bangalore right now"
  system:    follow_up / confirm_location
  AI says:   Just to confirm, could you work from the job's city?
  candidate: "no, I would need to relocate"
  system:    accept

AI asks [salary]: What are your salary expectations for this role?
  candidate: "I would prefer not to say right now"
  system:    accept

AI asks [notice_period]: What's your current notice period, or how soon would you be available to join?
  candidate: (silence)
  system:    recover / gentle_check
  AI says:   Hello, are you still there? Take your time.
  candidate: "do mahine"
  system:    accept

------------------------------------------------------------------------------
Call finished all its questions.
Captured: 9   Not captured: 1
  not captured - sales_executive_education_02: no answer given
Still to ask on a retry call: 1 question(s)

------------------------------------------------------------------------------
SCREENING REPORT: priya_nair.docx for Sales Executive
  Screening score: 87/100   ATS score: 37/100   Communication: needs_follow_up
  Answers: 8 of 10 usable   {'answered': 8, 'no_answer': 1, 'declined': 1}
  Strengths:
    - Answered with little hesitation or hedging.
  Risks:
    - Years of experience don't agree: 6 (introduction_01) vs 8 (experience_01).
    - Years of experience don't agree: 8 (experience_01) vs 6 (experience_02).
    - Stated experience (8 years) differs from the resume (6.8 years).
    - Claimed on the call but not on the resume: Salesforce.
    - Required by the job but not confirmed on the call: Zoho, CRM.
  Missing data:
    - Expected salary: not captured (candidate chose not to answer) - mandatory question.
    - No answer to "Do you hold any certifications relevant to this role?"

==============================================================================
Call 3a - a call that fails  (divya_menon.docx for digital_marketing, attempt 1)
==============================================================================

AI asks [introduction]: Could you briefly introduce yourself and walk me through your professional ...
  candidate: "I work in digital marketing, mostly social media campaigns"
  system:    accept

AI asks [education]: What is your highest educational qualification, and which field was it in?
  candidate: "B.Com"
  system:    accept

AI asks [education]: Do you hold any certifications relevant to this role?
  candidate: (silence)
  system:    recover / gentle_check
  AI says:   Hello, are you still there? Take your time.
  candidate: (silence)
  system:    recover / re_ask
  AI says:   Sorry, let me ask that again, a little slower.
  candidate: (silence)
  system:    skip_not_captured / move_on
  AI says:   No problem, we can come back to that.

AI asks [experience]: You're applying for the Digital Marketing Specialist position — could you w...
  candidate: "five years"  [line problem: low_confidence]
  system:    recover / ask_to_repeat
  AI says:   Sorry, I didn't catch that, could you say it again?
  candidate: "five years"  [line problem: low_confidence]
  system:    recover / fallback_question
  AI says:   Sure, let me put that another way.
  easier Q:  Roughly how many years have you been working, even if it is not exact?
  candidate: "five years"  [line problem: low_confidence]
  system:    skip_not_captured / move_on
  AI says:   No problem, we can come back to that.

AI asks [experience]: Have you worked in a Digital Marketing Specialist role, or something close ...
  candidate: "[static]"  [line problem: unintelligible]
  system:    recover / ask_to_repeat
  AI says:   Sorry, I didn't catch that, could you say it again?
  candidate: "[static]"  [line problem: unintelligible]
  system:    end_call
  AI says:   Sorry, the line doesn't seem great. We'll try you again shortly. Thank you ...

------------------------------------------------------------------------------
Call ended early: line_trouble
Captured: 2   Not captured: 3
  not captured - digital_marketing_education_02: no answer given
  not captured - digital_marketing_experience_01: the line was too noisy or unclear to understand
  not captured - digital_marketing_experience_02: the line was too noisy or unclear to understand
Still to ask on a retry call: 8 question(s)
Retry plan: status Failed, retry=True, at 2026-12-02T12:00 (retry in 60 minutes, inside the call window)

==============================================================================
Call 3b - the retry call, one hour later  (divya_menon.docx for digital_marketing, attempt 2)
==============================================================================

AI asks [education]: Do you hold any certifications relevant to this role?
  candidate: (silence)
  system:    recover / gentle_check
  AI says:   Hello, are you still there? Take your time.
  candidate: (silence)
  system:    recover / re_ask
  AI says:   Sorry, let me ask that again, a little slower.
  candidate: (silence)
  system:    skip_not_captured / move_on
  AI says:   No problem, we can come back to that.

AI asks [experience]: You're applying for the Digital Marketing Specialist position — could you w...
  candidate: "five years"
  system:    accept

AI asks [experience]: Have you worked in a Digital Marketing Specialist role, or something close ...
  candidate: "yes, about five years at a digital agency"
  system:    accept

AI asks [skills]: This role expects hands-on experience with Google Analytics 4, Google Ads, ...
  candidate: "I've used SEO and Google Ads"
  system:    follow_up / ask_missing_skill
  AI says:   The role also needs some skills you have not mentioned. Have you used any o...
  candidate: "I've used SEO and Google Ads"
  system:    accept

AI asks [skills]: Is there anything on that list you haven't used yet but would be confident ...
  candidate: "I would like to learn Meta Ads and Mailchimp"
  system:    accept

AI asks [location]: This role is based in Hyderabad, Telangana. Are you currently located there...
  candidate: "yes I'm in Hyderabad"
  system:    accept

AI asks [salary]: What are your salary expectations for this role?
  candidate: "around 8 lakhs per annum"
  system:    accept

AI asks [notice_period]: What's your current notice period, or how soon would you be available to join?
  candidate: "do mahine"
  system:    accept

------------------------------------------------------------------------------
Call finished all its questions.
Captured: 7   Not captured: 1
  not captured - digital_marketing_education_02: no answer given
Still to ask on a retry call: 1 question(s)

------------------------------------------------------------------------------
SCREENING REPORT: divya_menon.docx for Digital Marketing Specialist
  Screening score: 87/100   ATS score: 39/100   Communication: strong
  Answers: 9 of 10 usable   {'answered': 9, 'no_answer': 1}
  Strengths:
    - Strong overall screening score (87/100).
    - All 7 mandatory questions were answered clearly.
    - Stated experience (5 years) matches the resume (5.8 years).
    - Gave both an expected salary and a notice period.
    - Answered with little hesitation or hedging.
  Risks:
    - Claimed on the call but not on the resume: Google Ads, SEO.
    - Required by the job but not confirmed on the call: Google Analytics 4, Mailchimp, Meta Ads.
  Missing data:
    - No answer to "Do you hold any certifications relevant to this role?"

==============================================================================
Demo finished. These were simulated calls: no audio was spoken or heard.
```