import streamlit as st
from hs_ui import caveat, fam, hbar, money, pct, q, salary_ranges

st.title("Data & AI job market, today")

k = q("""
    select count(*) as n_open, count(distinct company_key) as n_companies,
           count(*) filter (where is_data_ai) as n_data_ai,
           avg((salary_mid_usd is not null)::int) filter (where is_data_ai) as sal_cov,
           median(salary_mid_usd) filter (where is_data_ai) as med_sal,
           avg(is_remote::int) filter (where is_data_ai) as remote_share,
           max(last_seen_at) as last_seen
    from marts.fct_postings where is_open and not is_duplicate
""").iloc[0]

c = st.columns(5)
c[0].metric("Open postings tracked", f"{k.n_open:,}", border=True)
c[1].metric("Companies", f"{k.n_companies:,}", border=True)
c[2].metric("Data & AI postings", f"{k.n_data_ai:,}", help="7 role families: data eng, analytics eng, "
            "data science, data analysis, ML eng, AI eng, research science", border=True)
c[3].metric("Median data & AI pay", money(k.med_sal), help=f"{pct(k.sal_cov)} of data & AI postings disclose pay",
            border=True)
c[4].metric("Remote data & AI", pct(k.remote_share), border=True)
st.caption(f"Last refreshed {k.last_seen:%Y-%m-%d %H:%M} UTC")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Where the demand is")
    d = q("""select role_family, count(*) as postings from marts.fct_postings
             where is_open and not is_duplicate and is_data_ai group by 1 order by 2 desc""")
    d["family"] = d.role_family.map(fam)
    st.altair_chart(hbar(d, "postings", "family", value_title="Open postings"), width="stretch")

with right:
    st.subheader("What it pays")
    s = q("""select * from marts.mart_salary_bands
             where seniority = 'all' and region = 'all' and role_family not in ('all')""")
    s["family"] = s.role_family.map(fam)
    st.altair_chart(salary_ranges(s, "family"), width="stretch")
    st.caption("Line = 10th-90th percentile, band = middle 50%, dot = median. Postings that disclose pay.")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Who is hiring")
    co = q("""select company_name, n_open_data_ai, median_salary_data_ai, remote_share_data_ai
              from marts.mart_company_hiring order by n_open_data_ai desc limit 15""")
    st.altair_chart(hbar(co, "n_open_data_ai", "company_name", value_title="Open data & AI postings",
                         tooltip=["company_name", "n_open_data_ai",
                                  {"field": "median_salary_data_ai", "format": "$,.0f", "title": "Median pay"}]),
                    width="stretch")
with right:
    st.subheader("Most requested skills")
    sk = q("""select skill_name, share_of_postings from marts.mart_skill_demand
              where role_family = 'all_data_ai' order by demand_rank limit 15""")
    st.altair_chart(hbar(sk, "share_of_postings", "skill_name", value_title="Share of data & AI postings", fmt=".0%"),
                    width="stretch")

st.subheader("Seniority mix")
sen = q("""select seniority, count(*) as postings from marts.fct_postings
           where is_open and not is_duplicate and is_data_ai group by 1""")
order = ["intern", "junior", "mid", "senior", "staff", "principal", "manager", "director", "executive"]
st.altair_chart(hbar(sen, "postings", "seniority", value_title="Open data & AI postings", sort=order,
                     height=230), width="stretch")
st.caption("Entry-level ('junior' + 'intern') roles are a small slice: most data & AI hiring targets experienced people.")
caveat()
