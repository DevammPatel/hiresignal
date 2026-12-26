import pandas as pd
import streamlit as st
from hs_ui import DATA_FAMILIES, caveat, fam, hbar, long_enough, money, q, resume_input

n_companies = q("select count(distinct company_key) as n from marts.fct_postings where is_open").n.iloc[0]
st.title("Find the data & AI job that fits you")
st.markdown(f"HireSignal reads the job boards of **{n_companies} tech companies** every day and shows you which roles "
            "match your resume, what they pay and which skills they ask for. Free, no sign-up.")

with st.container(border=True):
    st.subheader("Which jobs fit me?")
    text = resume_input(height=120)
    if st.button("Find my matches", type="primary") and long_enough(text):
        st.session_state.update(resume=text, match_now=True)
        st.switch_page("views/matcher.py")
    st.caption("You get your 25 best matches, with the skills you already have and the ones you're missing. "
               "Your resume is read in memory for this visit only and never stored.")

st.subheader("What does my market look like?")
family = st.pills("I'm looking for", ["all_data_ai", *DATA_FAMILIES], default="all_data_ai",
                  format_func=fam) or "all_data_ai"
st.session_state.family = family  # Latest roles opens on the same choice

IN_FAMILY = "f.is_open and not f.is_duplicate and f.is_data_ai and (? = 'all_data_ai' or f.role_family = ?)"
k = q(f"""
    with latest as (select max(last_seen_at) as at from marts.fct_postings)
    select count(*) as n_open, median(f.salary_mid_usd) as pay, count(f.salary_mid_usd) as n_pay,
           count(*) filter (where coalesce(f.published_at, f.first_seen_at) >= latest.at - to_days(7)) as n_new
    from marts.fct_postings f cross join latest where {IN_FAMILY}""", (family, family)).iloc[0]
close = q("select max(median_days_to_close) as days from ml.survival_curves where role_family = ?", (family,)).days.iloc[0]

c = st.columns(4)
c[0].metric("Open roles", f"{k.n_open:,.0f}", border=True)
c[1].metric("Published in the last 7 days", f"{k.n_new:,.0f}", border=True)
c[2].metric("Typical pay", money(k.pay), border=True,
            help=f"Median of the {k.n_pay:,.0f} open roles that publish a salary. Mostly US companies, all levels.")
c[3].metric("Half are gone after", "—" if pd.isna(close) else f"{close:.0f} days", border=True,
            help="How long postings stay up. Gone means taken down, not always filled.")

st.markdown("**Newest roles**")
jobs = q(f"""
    select f.title, f.company_name, coalesce(f.metro, f.location_raw) as location,
           f.salary_min_usd as lo, f.salary_max_usd as hi, f.url
    from marts.fct_postings f where {IN_FAMILY}
    order by coalesce(f.published_at, f.first_seen_at) desc, f.title limit 8""", (family, family))
jobs["pay"] = ["not posted" if pd.isna(lo) or pd.isna(hi) else money(lo) if lo == hi else f"{money(lo)} – {money(hi)}"
               for lo, hi in zip(jobs.lo, jobs.hi, strict=True)]
st.dataframe(jobs[["title", "company_name", "location", "pay", "url"]], hide_index=True, column_config={
    "title": st.column_config.TextColumn("Role", width="medium"), "company_name": "Company", "location": "Location",
    "pay": "Pay", "url": st.column_config.LinkColumn("Apply", display_text="open ↗", width="small")})
st.page_link("views/jobs.py", label="See and filter all roles", icon=":material/arrow_forward:")

left, right = st.columns([3, 2], gap="large")
with left:
    st.subheader("What should I learn?")
    skills = q("""select skill_name, share_of_postings from marts.mart_skill_demand
                  where role_family = ? order by demand_rank limit 10""", (family,))
    st.altair_chart(hbar(skills, "share_of_postings", "skill_name", value_title="Share of open roles that ask for it",
                         fmt=".0%"), width="stretch")
    st.page_link("views/skills.py", label="See which skills go together and pay more", icon=":material/arrow_forward:")
with right:
    st.subheader("What should I be paid?")
    st.markdown("Get an estimate for your role, level, location and skills, with an honest range around it.")
    st.page_link("views/salaries.py", label="Estimate a salary", icon=":material/arrow_forward:")

st.divider()
caveat()
st.caption("Curious how it's built? The data pipeline, models and tests are all "
           "[on GitHub](https://github.com/DevammPatel/hiresignal).")
