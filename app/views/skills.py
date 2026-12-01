import altair as alt
import streamlit as st
from hs_ui import FAMILY_LABELS, caveat, fam, hbar, q

st.title("Skills")

families = ["all_data_ai", "data_engineering", "analytics_engineering", "data_science", "data_analysis",
            "ml_engineering", "ai_engineering", "research_science"]
f = st.segmented_control("Role family", families, format_func=fam, default="all_data_ai")
f = f or "all_data_ai"

d = q("select * from marts.mart_skill_demand where role_family = ? order by demand_rank limit 25", (f,))
n_family = int(d.n_family_postings.iloc[0]) if len(d) else 0
st.subheader(f"Top skills · {fam(f)} ({n_family:,} open postings)")
st.altair_chart(hbar(d, "share_of_postings", "skill_name", value_title="Share of postings mentioning the skill",
                     fmt=".0%", tooltip=["skill_name", "category", alt.Tooltip("share_of_postings:Q", format=".1%"),
                                         "n_postings"]), width="stretch")

st.subheader("Do skills pay?")
st.caption("Median pay of postings that ask for the skill vs. postings in the same family that don't. "
           "Correlation, not causation: skills travel with seniority and employer.")
prem = d[d.salary_premium_pct.notna()][["skill_name", "n_postings", "median_salary_with", "median_salary_without",
                                         "salary_premium_pct"]].sort_values("salary_premium_pct", ascending=False)
st.dataframe(prem, hide_index=True, column_config={
    "skill_name": "Skill", "n_postings": st.column_config.NumberColumn("Postings"),
    "median_salary_with": st.column_config.NumberColumn("Median pay with", format="$%,.0f"),
    "median_salary_without": st.column_config.NumberColumn("Median pay without", format="$%,.0f"),
    "salary_premium_pct": st.column_config.NumberColumn("Difference", format="percent"),
})

st.subheader("What goes together")
skills = q("select skill_id, skill_name from marts.dim_skills order by skill_name")
names = dict(zip(skills.skill_id, skills.skill_name, strict=True))
pick = st.selectbox("Postings that ask for…", list(names), index=list(names).index("dbt"), format_func=names.get)
co = q("""
    select case when skill_a = ? then skill_b else skill_a end as partner, n_both, lift,
           case when skill_a = ? then p_b_given_a else p_a_given_b end as p_partner
    from marts.mart_skill_cooccurrence where ? in (skill_a, skill_b)
    order by p_partner desc limit 15""", (pick, pick, pick))
co["partner_name"] = co.partner.map(names)
if co.empty:
    st.info("Not enough co-occurring postings for this skill yet.")
else:
    st.altair_chart(hbar(co, "p_partner", "partner_name", value_title=f"…also ask for (share of {names[pick]} postings)",
                         fmt=".0%", tooltip=["partner_name", alt.Tooltip("p_partner:Q", format=".0%", title="share"),
                                             alt.Tooltip("lift:Q", format=".1f", title="lift vs chance"), "n_both"]),
                    width="stretch")

st.subheader("Role archetypes (by skills, not titles)")
st.caption("Non-negative matrix factorisation of the posting x skill matrix. Titles are marketing; "
           "the skill mix is what the job actually is.")
a = q("select archetype_id, label, n_postings, top_skills from ml.skill_archetypes order by n_postings desc")
mix = q("""select archetype_id, role_family, n from ml.archetype_role_mix""")
top_fam = (mix.sort_values("n", ascending=False).groupby("archetype_id").head(1)
           .set_index("archetype_id").role_family.map(fam))
a["most common family"] = a.archetype_id.map(top_fam)
a["top_skills"] = a.top_skills.apply(lambda s: ", ".join(s))
st.dataframe(a.drop(columns=["archetype_id"]), hide_index=True, column_config={
    "label": "Archetype", "n_postings": "Postings", "top_skills": "Defining skills"})
_ = FAMILY_LABELS
caveat()
