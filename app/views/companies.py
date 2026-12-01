import streamlit as st
from hs_ui import caveat, fam, q

st.title("Companies hiring for data & AI")

co = q("""select company_name, company_key, n_open_data_ai, n_open_postings, data_ai_share, median_salary_data_ai,
                 remote_share_data_ai, senior_plus_share_data_ai, top_data_ai_family
          from marts.mart_company_hiring where n_open_data_ai > 0 order by n_open_data_ai desc""")
co["top_data_ai_family"] = co.top_data_ai_family.map(fam)
st.dataframe(co.drop(columns=["company_key"]), hide_index=True, height=420, column_config={
    "company_name": "Company",
    "n_open_data_ai": st.column_config.ProgressColumn("Data & AI postings", format="%d", min_value=0,
                                                      max_value=int(co.n_open_data_ai.max())),
    "n_open_postings": "All postings",
    "data_ai_share": st.column_config.NumberColumn("Data & AI share", format="percent"),
    "median_salary_data_ai": st.column_config.NumberColumn("Median data & AI pay", format="$%,.0f"),
    "remote_share_data_ai": st.column_config.NumberColumn("Remote share", format="percent"),
    "senior_plus_share_data_ai": st.column_config.NumberColumn("Senior+ share", format="percent"),
    "top_data_ai_family": "Most-hired family",
})

pick = st.selectbox("Open data & AI roles at", co.company_key, format_func=dict(zip(co.company_key, co.company_name,
                                                                                     strict=True)).get)
roles = q("""select title, role_family, seniority, coalesce(metro, location_raw) as location, workplace_type,
                    salary_min_usd, salary_max_usd, url
             from marts.fct_postings where company_key = ? and is_open and not is_duplicate and is_data_ai
             order by role_family, title""", (pick,))
roles["role_family"] = roles.role_family.map(fam)
st.dataframe(roles, hide_index=True, column_config={
    "title": "Title", "role_family": "Family", "seniority": "Level", "location": "Location",
    "workplace_type": "Workplace",
    "salary_min_usd": st.column_config.NumberColumn("Pay from", format="$%,.0f"),
    "salary_max_usd": st.column_config.NumberColumn("Pay to", format="$%,.0f"),
    "url": st.column_config.LinkColumn("Posting", display_text="open ↗"),
})
caveat()
