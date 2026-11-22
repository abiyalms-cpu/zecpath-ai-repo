"""
Day 28 -- Sample screening reports.

Three simulated screening calls, each for a real candidate in the repo
against a real job, run through the whole Day 24-28 pipeline to produce the
sample reports the brief asks for. The candidates, resume data, question
banks, job descriptions and ATS scores are all real files in this repo; only
the spoken answers are written by hand, because there is still no real call
audio (screening_ai/call_handler.py is the Day 1 stub).

Each case is built to show a different kind of report:
- a clean call with one real gap,
- a mixed call with contradictions and a vague answer,
- a thin call with silence and unconfirmed skills.

Run from the repo root to (re)generate the files:
    python -m screening_ai.sample_report_cases
"""

from screening_ai.screening_report import export_report, generate_report_from_answers

SAMPLE_CASES = [
    {
        "name": "Clean call, one gap",
        "candidate_id": "karthik_subramaniam.docx",
        "job_id": "financial_analyst",
        "answers": {
            "financial_analyst_introduction_01":
                "I'm a financial analyst with about seven years of experience, mostly in forecasting and budgeting",
            "financial_analyst_education_01": "I did my MBA in Finance from Delhi University",
            "financial_analyst_education_02": "Yes, I completed my FRM Level 1 certification two years ago",
            "financial_analyst_experience_01": "seven years",
            "financial_analyst_experience_02":
                "Yes, I worked as a financial analyst for seven years at a consulting firm",
            "financial_analyst_skills_01": "I've worked with Excel and Power BI",
            "financial_analyst_skills_02":
                "I haven't used SAP FICO yet but I'd pick it up quickly, I've worked with other ERP tools",
            "financial_analyst_location_01": "yes I'm based in Mumbai",
            "financial_analyst_salary_01": "around 15 lakhs per annum",
            "financial_analyst_notice_period_01": "thirty days",
        },
    },
    {
        "name": "Mixed call, contradictions and a vague answer",
        "candidate_id": "priya_nair.docx",
        "job_id": "sales_executive",
        "answers": {
            "sales_executive_introduction_01":
                "um, so I've been in sales for, like, around six years, mostly B2B, handling client accounts",
            "sales_executive_education_01": "um, I have a BBA in, uh, marketing",
            "sales_executive_education_02": "no not really",
            "sales_executive_experience_01": "um, eight years",
            "sales_executive_experience_02":
                "yes, so I worked as a sales executive for, um, about six years at an FMCG company",
            "sales_executive_skills_01": "uh, I have used negotiation and, like, a bit of Salesforce",
            "sales_executive_skills_02": "I think maybe I could pick up Zoho, probably quite quickly",
            "sales_executive_location_01": "um, no, I would need to relocate",
            "sales_executive_salary_01": "it depends on the role, market rate",
            "sales_executive_notice_period_01": "um, one month",
        },
    },
    {
        "name": "Thin call, silence and unconfirmed skills",
        "candidate_id": "divya_menon.docx",
        "job_id": "digital_marketing",
        "answers": {
            "digital_marketing_introduction_01": "I work in digital marketing, mostly social media campaigns",
            "digital_marketing_education_01": "B.Com",
            # education_02 left out: the candidate said nothing
            "digital_marketing_experience_01": "five years",
            "digital_marketing_experience_02": "yes, about five years at a digital agency",
            "digital_marketing_skills_01": "I've used SEO and Google Ads",
            "digital_marketing_skills_02": "I would like to learn Meta Ads and Mailchimp",
            "digital_marketing_location_01": "yes I'm in Hyderabad",
            "digital_marketing_salary_01": "around 8 lakhs per annum",
            # notice_period_01 left out: the candidate said nothing
        },
    },
]


def generate_sample_reports(output_dir="data/screening_reports"):
    """Build and write all three sample reports. Returns the list of
    (case name, json path, markdown path)."""
    written = []
    for case in SAMPLE_CASES:
        report = generate_report_from_answers(case["candidate_id"], case["job_id"], case["answers"])
        json_path, md_path = export_report(report, output_dir=output_dir)
        written.append((case["name"], json_path, md_path))
    return written


if __name__ == "__main__":
    for name, json_path, md_path in generate_sample_reports():
        print(f"{name}\n  {json_path}\n  {md_path}")