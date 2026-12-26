import joblib
import pandas as pd
import streamlit as st
from hs_ui import DATA_FAMILIES, SENIORITY, build, caveat, fam, money, q, read_json, salary_ranges

st.title("Salaries")

regions = q("select distinct region from marts.mart_salary_bands where region != 'all' order by 1").region.tolist()
region = st.segmented_control("Region", ["all", *regions], default="all",
                              format_func=lambda r: "All regions" if r == "all" else r) or "all"

by_fam = q("select * from marts.mart_salary_bands where seniority = 'all' and region = ?", (region,))
by_fam = by_fam[by_fam.role_family != "all"]
by_fam["family"] = by_fam.role_family.map(fam)
st.subheader("By role family")
st.altair_chart(salary_ranges(by_fam, "family"), width="stretch")

f = st.selectbox("Seniority ladder for", DATA_FAMILIES, format_func=fam, index=DATA_FAMILIES.index("data_science"))
lad = q("select * from marts.mart_salary_bands where role_family = ? and region = ? and seniority != 'all'",
        (f, region))
if lad.empty:
    st.info("Fewer than 5 postings with pay for every level in this slice; widen the region.")
else:
    order = [s for s in SENIORITY if s in set(lad.seniority)]
    st.altair_chart(salary_ranges(lad, "seniority", sort_by=order), width="stretch")
    st.caption("Career ladder top to bottom. Intern pay is annualised from hourly rates. "
               "Levels with fewer than 5 disclosed salaries are hidden. 'Mid' also holds every title that names no level, "
               "and some top-paying labs never name one, so it can pay more than 'senior'.")

st.divider()
st.subheader("Estimate a salary")
summary = read_json(build().evals / "ml_summary.json").get("salary_model", {})
m = summary.get("model", {})
if m:
    st.caption(
        f"Gradient-boosted quantile model trained on {summary.get('n_train', 0):,} postings with disclosed pay from "
        f"{summary.get('n_companies', 0)} companies. Evaluated on companies it never saw (grouped CV): median error "
        f"{m.get('median_ape', 0):.1%} vs {summary['baseline_family_x_seniority_median']['median_ape']:.1%} for a "
        f"role x level lookup; 80% interval is conformally calibrated (coverage {m.get('conformal_pi80_coverage', 0):.0%})."
    )


@st.cache_resource(max_entries=2)
def model(path: str, revision: str):
    return joblib.load(path)


try:
    mdl = model(str(build().model), build().revision)
except FileNotFoundError:
    st.warning("Model not trained yet: run `uv run hiresignal train`.")
    st.stop()

skills = q("select skill_id, skill_name from marts.dim_skills order by skill_name")
skill_names = dict(zip(skills.skill_id, skills.skill_name, strict=True))
with st.form("estimate"):
    c1, c2, c3 = st.columns(3)
    title = c1.text_input("Job title", "Senior Data Engineer")
    families = [x for x in DATA_FAMILIES if x in mdl.categories["role_family"]]
    rf = c1.selectbox("Role family", families, format_func=fam)  # starts on data engineering, like the example title
    sen = c2.selectbox("Seniority", [s for s in SENIORITY if s in mdl.categories["seniority"]], index=3)
    yoe = c2.number_input("Years of experience required", 0, 20, 5)
    metro = c3.selectbox("Metro", ["(none / other)", *mdl.categories["metro"]])
    country = c3.selectbox("Country", mdl.categories["country_code"],
                           index=mdl.categories["country_code"].index("US") if "US" in mdl.categories["country_code"] else 0)
    remote = c3.toggle("Remote", False)
    picked = st.multiselect("Skills", list(skill_names), default=["python", "sql", "airflow", "dbt", "spark"],
                            format_func=skill_names.get)
    go = st.form_submit_button("Estimate", type="primary")

if go:
    from hiresignal.enrich.location import EUROPE, REGION

    region_val = REGION.get(country) or ("Europe" if country in EUROPE else "Other")
    row = pd.DataFrame([{
        "title": title, "role_family": rf, "seniority": sen, "region": region_val, "country_code": country,
        "metro": None if metro.startswith("(") else metro, "workplace_type": "remote" if remote else None,
        "is_remote": int(remote), "years_experience_min": yoe, "n_skills": len(picked), "skills": picked,
    }])
    p = mdl.predict(row).iloc[0]
    c = st.columns(3)
    c[0].metric("Low (10th pct)", money(p.p10), border=True)
    c[1].metric("Estimate (median)", money(p.p50), border=True)
    c[2].metric("High (90th pct)", money(p.p90), border=True)
    st.caption("An 80% range for an unseen employer: the band is wide on purpose. Pay varies a lot between "
               "companies for the same title.")
caveat()
