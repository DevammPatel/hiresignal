import httpx
import streamlit as st
from hs_ui import build, cursor

from hiresignal.llm.client import LLMClient, explain_failure
from hiresignal.llm.sql_agent import UnsafeSQL, ask, run_with_timeout, validate_sql

st.title("Ask the data")

client = LLMClient(min_interval_s=0, attempts=2, timeout_s=30)


@st.cache_data(ttl=3600, max_entries=200, show_spinner="Writing and checking SQL…")
def answer(question: str, model: str, revision: str):
    """Asked once per question and build: Streamlit reruns the page on every click, and free limits are small."""
    return ask(question, client, cursor())


examples = [
    "Which 10 companies pay the highest median salary for data engineers?",
    "What share of AI engineering postings are remote, by region?",
    "Which skills appear most in analytics engineering postings that mention dbt?",
]

if client.available:
    st.caption(f"Natural language -> SQL with `{client.model}`. Every query is parsed and checked (read-only, "
               "SELECT only, allow-listed tables, row limit, timeout) before it runs. Questions are sent to an outside "
               "AI service, so leave out personal details.")
    question = st.text_input("Question", placeholder=examples[0], max_chars=300)
    st.pills("Try", examples, key="ex")
    question = question or st.session_state.get("ex")
    if question:
        try:
            ans = answer(question, client.model, build().revision)
        except httpx.HTTPError as e:
            ans = None
            st.warning(explain_failure(e))
        if ans and ans.sql:
            st.code(ans.sql, language="sql")
        if ans and ans.error:
            st.error(f"That question didn't turn into a working query. Try wording it differently. ({ans.error})")
        elif ans:
            st.write(ans.explanation)
            st.dataframe(ans.data, hide_index=True)
else:
    st.info("Questions in plain English are off here because no language model is connected. You can query the "
            "same data with SQL below. Running your own copy? Set `LLM_BASE_URL`, `LLM_MODEL` and `LLM_API_KEY` "
            "(Gemini, Groq and Ollama have free options).")

st.subheader("Guarded SQL console")
st.caption("The same guardrails the LLM's SQL goes through. Try `drop table marts.fct_postings` or "
           "`select * from read_csv('/etc/passwd')` to see them block it.")
sql = st.text_area("SQL", height=140, value=(
    "select role_family, count(*) as open_postings, median(salary_mid_usd) as median_pay\n"
    "from marts.fct_postings\nwhere is_open and not is_duplicate and is_data_ai\ngroup by 1 order by 2 desc"))
if st.button("Run", type="primary"):
    try:
        safe = validate_sql(sql)
        st.dataframe(run_with_timeout(cursor(), safe), hide_index=True)
    except UnsafeSQL as e:
        st.error(f"Blocked by guardrails: {e}")
    except Exception as e:  # noqa: BLE001
        st.error(f"Query error: {e}")
