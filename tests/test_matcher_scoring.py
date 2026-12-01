import pandas as pd
import pytest

from hiresignal.matching.matcher import hybrid_score, rank_candidates, skill_fit

RESUME = {"python", "sql", "dbt", "airflow", "spark", "snowflake", "kafka"}


def _cand(rows):
    return pd.DataFrame([
        {"posting_key": key, "title": title, "company_name": company, "location": None, "url": None,
         "skills": skills, "salary_min_usd": None, "salary_max_usd": None, "semantic": semantic}
        for key, title, company, skills, semantic in rows
    ])


# Seen on the real index (data-engineer resume): a vague post listing two skills ranked first because the
# first version scored only the share of the *posting's* skills the resume has (2/2 = 100%).
REAL_CASE = _cand([
    ("hn:1", "Software Engineer & Data Analyst", "Early-stage Startup", ["python", "sql"], 0.6984),
    ("ashby:1", "Principal Data Engineer", "Wayve", ["python", "spark", "data_quality"], 0.7509),
    ("gh:1", "Data Engineer", "Sigma Computing",
     ["python", "sql", "snowflake", "spark", "airflow", "dbt", "databricks", "dagster", "fivetran", "etl",
      "data_warehousing", "data_governance", "aws", "gcp", "ai_agents"], 0.8126),
])


def test_dice_is_the_f1_of_coverage_and_usage():
    fit = skill_fit(RESUME, ["python", "sql", "spark", "aws", "gcp"])
    assert (fit.matched, fit.listed, fit.yours) == (3, 5, 7)
    assert fit.coverage == pytest.approx(3 / 5)
    assert fit.usage == pytest.approx(3 / 7)
    assert fit.dice == pytest.approx(2 * fit.coverage * fit.usage / (fit.coverage + fit.usage))


def test_a_posting_listing_two_skills_is_not_a_perfect_fit_for_a_broad_resume():
    thin = skill_fit(RESUME, ["python", "sql"])
    assert thin.coverage == 1.0
    assert thin.dice == pytest.approx(4 / 9)
    assert thin.dice < skill_fit(RESUME, REAL_CASE.skills[2]).dice


def test_identical_skill_sets_fit_perfectly():
    assert skill_fit(RESUME, sorted(RESUME)).dice == 1.0


def test_empty_sides():
    assert skill_fit(RESUME, []).dice == 0.0
    assert skill_fit(RESUME, None).listed == 0
    assert skill_fit(set(), []).dice == 0.0


def test_resume_without_recognised_skills_ranks_on_meaning_alone():
    fit = skill_fit(set(), ["python"])
    assert hybrid_score(0.8, fit) == pytest.approx(0.6)  # (0.8 - 0.5) / 0.5


def test_semantic_baseline_ignores_skills():
    assert hybrid_score(0.8, skill_fit(RESUME, ["python"]), method="semantic") == pytest.approx(0.6)


def test_unknown_method_is_rejected():
    with pytest.raises(ValueError):
        hybrid_score(0.8, skill_fit(RESUME, ["python"]), method="bm25")


def test_close_match_outranks_vague_posting():
    ranked = rank_candidates(REAL_CASE, RESUME, {}, top_k=3)
    assert [m.company_name for m in ranked] == ["Sigma Computing", "Wayve", "Early-stage Startup"]
    assert [m.score for m in ranked] == pytest.approx([0.6093, 0.4814, 0.4063], abs=1e-3)
    top = ranked[0]
    assert (top.n_matched, top.n_listed) == (6, 15)
    assert top.matched_skills == ["python", "sql", "snowflake", "spark", "airflow", "dbt"]


def test_coverage_method_reproduces_the_first_versions_ranking():
    ranked = rank_candidates(REAL_CASE, RESUME, {}, top_k=3, method="coverage")
    assert [m.company_name for m in ranked] == ["Early-stage Startup", "Wayve", "Sigma Computing"]
    assert [m.score for m in ranked] == pytest.approx([0.6079, 0.5595, 0.5464], abs=1e-3)


def test_same_role_in_several_cities_is_shown_once():
    cand = _cand([
        ("gh:1", "Data Engineer", "Acme", ["python", "sql"], 0.80),
        ("gh:2", "Data Engineer", "Acme", ["python", "sql"], 0.79),
        ("gh:3", "Analytics Engineer", "Acme", ["dbt", "sql"], 0.70),
    ])
    assert [m.posting_key for m in rank_candidates(cand, RESUME, {}, top_k=5)] == ["gh:1", "gh:3"]
