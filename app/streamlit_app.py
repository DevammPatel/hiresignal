"""HireSignal app entrypoint (Streamlit Community Cloud picks up streamlit_app.py by default)."""

import streamlit as st

st.set_page_config(page_title="HireSignal", page_icon=":material/radar:", layout="wide")

pages = {
    "Market": [
        st.Page("views/overview.py", title="Market overview", icon=":material/insights:", default=True),
        st.Page("views/skills.py", title="Skills", icon=":material/psychology:"),
        st.Page("views/salaries.py", title="Salaries", icon=":material/payments:"),
        st.Page("views/companies.py", title="Companies", icon=":material/apartment:"),
    ],
    "AI tools": [
        st.Page("views/matcher.py", title="Resume matcher", icon=":material/person_search:"),
        st.Page("views/ask.py", title="Ask the data", icon=":material/forum:"),
    ],
    "Platform": [
        st.Page("views/health.py", title="Pipeline health", icon=":material/monitor_heart:"),
    ],
}
nav = st.navigation(pages)
with st.sidebar:
    st.markdown("**HireSignal** · open job-market intelligence for data & AI roles, rebuilt daily for $0.")
nav.run()
