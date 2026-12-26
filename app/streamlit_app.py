"""HireSignal app entrypoint (Streamlit Community Cloud picks up streamlit_app.py by default)."""

import os
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

st.set_page_config(page_title="HireSignal", page_icon=":material/radar:", layout="wide")



def use_the_code_on_disk() -> None:
    """A push updates the files under the running app. Streamlit re-reads the pages but keeps the modules they import,
    so a new page could meet old code. When any source file has changed, forget the loaded modules and cached results."""
    app = Path(__file__).resolve().parent
    files = [*app.glob("*.py"), *(app.parent / "src").rglob("*.py")]
    code = str(hash(tuple(sorted((str(f), f.stat().st_mtime_ns) for f in files))))
    if os.environ.get("HIRESIGNAL_APP_CODE") != code:
        for name in [m for m in sys.modules if m == "hs_ui" or m.split(".")[0] == "hiresignal"]:
            sys.modules.pop(name, None)
        st.cache_data.clear()
        st.cache_resource.clear()
        os.environ["HIRESIGNAL_APP_CODE"] = code


use_the_code_on_disk()
from hs_ui import q  # noqa: E402 - page config has to come first

pages = {
    "": [st.Page("views/home.py", title="Home", icon=":material/home:", default=True)],
    "Find a job": [
        st.Page("views/matcher.py", title="Resume matcher", icon=":material/person_search:"),
        st.Page("views/jobs.py", title="Latest roles", icon=":material/work:"),
        st.Page("views/salaries.py", title="Salaries", icon=":material/payments:"),
        st.Page("views/skills.py", title="Skills", icon=":material/psychology:"),
    ],
    "The market": [
        st.Page("views/overview.py", title="Overview", icon=":material/insights:"),
        st.Page("views/trends.py", title="Trends", icon=":material/trending_up:"),
        st.Page("views/companies.py", title="Companies", icon=":material/apartment:"),
    ],
    "Behind the scenes": [
        st.Page("views/ask.py", title="Ask the data", icon=":material/forum:"),
        st.Page("views/health.py", title="Pipeline health", icon=":material/monitor_heart:"),
    ],
}
nav = st.navigation(pages)
with st.sidebar:
    st.markdown("**HireSignal** · data & AI jobs that fit you, what they pay and what to learn. Updated daily.")
    as_of = q("select max(run_at) as t from marts.mart_pipeline_runs").t.iloc[0]
    age_days = (pd.Timestamp.now(tz="UTC") - as_of).days
    st.caption(f"Data from {as_of:%b %d, %Y}")
    if age_days >= 3:
        st.warning(f"The last update was {age_days} days ago, so some of these jobs may be gone.")
    st.caption("[Code](https://github.com/DevammPatel/hiresignal) · "
               "[Dataset](https://huggingface.co/datasets/Devamm12/hiresignal) · "
               "[Data model](https://devammpatel.github.io/hiresignal/)")
nav.run()
