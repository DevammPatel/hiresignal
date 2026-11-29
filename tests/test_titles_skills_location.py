import pytest

from hiresignal.enrich.location import normalize_location
from hiresignal.enrich.skills import extract_skills
from hiresignal.enrich.titles import role_family, seniority, years_experience_min

# Every case here is a real title seen in the data that an earlier rule version got wrong.
FAMILY_CASES = {
    "Data Center Technician": "hardware_ops",
    "Staff Technical Program Manager, Data Engineering": "program_management",
    "Technical Recruiter - Machine Learning Engineers": "people_recruiting",
    "Marketing Data Scientist": "data_science",
    "Product Manager, Data Platform": "product",
    "Engineering Manager, Data Platform Foundations": "data_engineering",
    "Security Analyst": "risk_compliance",
    "Senior Data Engineer II": "data_engineering",
    "Analytics Engineer": "analytics_engineering",
    "Senior User Experience Researcher": "design",
    "Research Scientist, AI Safety": "research_science",
    "Applied AI Engineer, Codex": "ai_engineering",
    "Machine Learning Engineer, Pricing": "ml_engineering",
    "Sr. Radiation Effects Engineer": "hardware_engineering",
    "Senior Software Engineer, Backend": "software_engineering",
    "Marketing Analyst": "data_analysis",
    "Business Systems Analyst": "operations",
    "Member of Technical Staff": "software_engineering",
    "Sales Engineer, Machine Learning": "sales",
    "Software Engineer - Graph Analytics": "software_engineering",
    "Data Annotation Specialist": "data_annotation",
}


@pytest.mark.parametrize("title,expected", FAMILY_CASES.items())
def test_role_family(title, expected):
    assert role_family(title) == expected


@pytest.mark.parametrize("title,expected", [
    ("Senior Staff ML Engineer", "staff"), ("Member of Technical Staff", "mid"),
    ("Data Engineer Intern (Summer 2027)", "intern"), ("Engineering Manager, Data", "manager"),
    ("Associate Data Scientist", "junior"), ("Head of Data", "executive"), ("Principal Data Scientist", "principal"),
])
def test_seniority(title, expected):
    assert seniority(title) == expected


def test_skills_context_rules():
    text = "You know Python, R, SQL and Go. Experience with dbt and Airflow. R&D budget. Let's go to market."
    found = set(extract_skills("Data Engineer", text))
    assert {"python", "r_lang", "sql", "go", "dbt", "airflow"} <= found
    assert not {"java"} & found


def test_r_and_go_false_positives():
    found = set(extract_skills("Analyst", "Our R&D team will go to market. Go-to-market strategy."))
    assert "r_lang" not in found and "go" not in found


def test_vendor_self_mentions_dropped():
    text = "Join Snowflake to build the Snowflake Data Cloud using SQL."
    assert "snowflake" not in extract_skills("Engineer", text, company_key="snowflake")
    assert "snowflake" in extract_skills("Engineer", text, company_key="acme")


def test_analyst_work_is_recognised():
    text = ("Build dashboards in Tableau and own weekly KPI reporting. Run cohort and funnel analyses, "
            "present insights to leadership, and keep the business intelligence layer in Google Sheets tidy.")
    found = set(extract_skills("Data Analyst", text))
    assert {"dashboards", "kpis", "reporting", "cohort_funnel", "data_storytelling", "business_intelligence",
            "spreadsheets", "tableau"} <= found


def test_analyst_skill_false_positives():
    text = "This role is reporting to the VP of Data (reporting line: CTO). We meet bi-weekly; you will excel."
    found = set(extract_skills("Analyst", text))
    assert not {"reporting", "business_intelligence", "excel", "kpis"} & found


def test_resume_phrasing_is_recognised():
    # Resumes are written in the past tense; postings in the present. Both must map to the same skills.
    text = "Presented insights to leadership, automated weekly reports and visualized data in Tableau."
    assert {"data_storytelling", "reporting", "dashboards"} <= set(extract_skills("", text))
    assert "reporting" not in extract_skills("Manager", "You will have 3 direct reports and report to the VP.")


def test_power_bi_does_not_imply_generic_bi():
    # Power BI has its own skill; counting it as "BI" too would double-count it and fake a co-occurrence.
    assert {"power_bi"} == {s for s in extract_skills("Analyst", "Build Power BI dashboards.") if "bi" in s}
    assert {"power_bi", "business_intelligence"} <= set(extract_skills("Analyst", "BI tools such as Power BI."))


def test_years_experience():
    assert years_experience_min("5+ years of experience in data engineering; 3 years experience with Spark") == 3
    assert years_experience_min("no requirement") is None


@pytest.mark.parametrize("raw,country,metro,remote", [
    ("San Francisco, CA", "US", "San Francisco Bay Area", False),
    ("Remote - US", "US", None, True),
    ("London, UK", "GB", "London", False),
    ("Bengaluru, India", "IN", "Bengaluru", False),
    ("Austin, TX", "US", "Austin", False),
    ("Toronto, Ontario", "CA", "Toronto", False),
])
def test_location(raw, country, metro, remote):
    loc = normalize_location(raw)
    assert (loc["country_code"], loc["metro"], loc["is_remote"]) == (country, metro, remote)


RESEARCH = {"pretraining", "post_training", "reinforcement_learning", "distributed_training", "inference_optimization",
            "multimodal", "interpretability", "research_publications"}


def test_research_vocabulary_is_recognised():
    text = ("Pre-training and post-training of large models: RLHF, reward modeling and RL with verifiable rewards. "
            "Distributed training with FSDP and tensor parallelism; inference optimization (quantization, KV cache). "
            "Multimodal (vision-language) models and interpretability research. Publications at top venues "
            "such as NeurIPS.")
    assert set(extract_skills("Research Scientist", text)) >= RESEARCH


def test_research_skill_false_positives():
    # Each of these fired on real postings before the alias was narrowed.
    def skills(text):
        return set(extract_skills("Engineer", text))

    assert "post_training" not in skills("Benefits: PPO and HMO medical plans. Work with Legal and the DPO on GDPR.")
    assert "research_publications" not in skills("All code is peer-reviewed. Read our white papers and trade "
                                                 "publications. Interns may not share published work.")
    assert "inference_optimization" not in skills("Operate cryogenic distillation columns; tune Data Center "
                                                  "Quantized Congestion Notification.")
    assert skills("Apply post-training quantization to our models.") & RESEARCH == {"inference_optimization"}
    assert "reinforcement_learning" not in skills("See the URL in the rl docs.")


def test_research_resume_phrasing():
    text = ("Selected Publications\r\nJ. Doe et al. Scaling laws for RL. ICLR 2025.\r\n"
            "Post-trained a 7B model, then distilled the model into a 1B student.")
    assert {"research_publications", "post_training", "reinforcement_learning",
            "inference_optimization"} <= set(extract_skills("", text))
