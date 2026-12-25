"""HireSignal app entrypoint (Streamlit Community Cloud picks up streamlit_app.py by default)."""

import pandas as pd
import streamlit as st

st.set_page_config(page_title="HireSignal", page_icon=":material/radar:", layout="wide")

from hs_ui import q  # noqa: E402 - page config has to come first

pages = {
    "Market": [
        st.Page("views/overview.py", title="Market overview", icon=":material/insights:", default=True),
        st.Page("views/trends.py", title="Trends", icon=":material/trending_up:"),
        st.Page("views/skills.py", title="Skills", icon=":material/psychology:"),
        st.Page("views/salaries.py", title="Salaries", icon=":material/payments:"),
        st.Page("views/companies.py", title="Companies", icon=":material/apartment:"),
    ],
    "Find a job": [
        st.Page("views/jobs.py", title="Latest roles", icon=":material/work:"),
        st.Page("views/matcher.py", title="Resume matcher", icon=":material/person_search:"),
    ],
    "Data": [
        st.Page("views/ask.py", title="Ask the data", icon=":material/forum:"),
        st.Page("views/health.py", title="Pipeline health", icon=":material/monitor_heart:"),
    ],
}
nav = st.navigation(pages)
with st.sidebar:
    st.markdown("**HireSignal** · open job-market intelligence for data & AI roles, rebuilt daily for $0.")
    as_of = q("select max(run_at) as t from marts.mart_pipeline_runs").t.iloc[0]
    age_days = (pd.Timestamp.now(tz="UTC") - as_of).days
    st.caption(f"Data from {as_of:%b %d, %Y}")
    if age_days >= 3:
        st.warning(f"The last update was {age_days} days ago, so some of these jobs may be gone.")
    st.caption("[Code](https://github.com/DevammPatel/hiresignal) · "
               "[Dataset](https://huggingface.co/datasets/Devamm12/hiresignal) · "
               "[Data model](https://devammpatel.github.io/hiresignal/)")
nav.run()
