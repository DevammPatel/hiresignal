import pandas as pd
import streamlit as st
from hs_ui import build, pct, q, read_json

from hiresignal import config

st.title("Pipeline health")

runs = q("select * from marts.mart_pipeline_runs order by run_at desc")
last = runs.iloc[0]
c = st.columns(5)
c[0].metric("Last run", f"{last.run_at:%b %d}", help=f"{last.run_at:%H:%M} UTC", border=True)
c[1].metric("Boards OK", f"{last.board_success_rate:.1%}", help=f"{last.boards_ok} of {last.boards_attempted} job boards answered", border=True)
c[2].metric("Jobs seen", f"{int(last.postings_observed):,}", border=True)
c[3].metric("New or edited", f"{int(last.new_or_changed_payloads):,}",
            help="Only changed content is stored (content-addressed change data capture)", border=True)
c[4].metric("Slow fetch (p95)", f"{last.p95_fetch_ms / 1000:.1f}s", border=True)
st.dataframe(runs, hide_index=True, column_config={
    "board_success_rate": st.column_config.NumberColumn("Success", format="percent"),
    "change_rate": st.column_config.NumberColumn("Change rate", format="percent")})

st.subheader("dbt build: models, data tests, unit tests, contracts")
rr = read_json(build().run_results)
if rr:
    res = pd.DataFrame([{"node": r["unique_id"].split(".", 2)[-1], "type": r["unique_id"].split(".")[0],
                         "status": r["status"], "seconds": round(r.get("execution_time", 0), 2),
                         "failures": r.get("failures")} for r in rr["results"]])
    tests = res[res.type.isin(["test", "unit_test"])]
    n_models = int(((res.type == "model") & (res.status == "success")).sum())
    n_pass = int((tests.status == "pass").sum())
    c = st.columns(5)
    c[0].metric("Models built", n_models, border=True)
    c[1].metric("Tests passed", n_pass, help=f"{n_pass} of {len(tests)} data + unit tests", border=True)
    c[2].metric("Warnings", int((tests.status == "warn").sum()), border=True)
    c[3].metric("Errors / failures", int(res.status.isin(["error", "fail"]).sum()), border=True)
    c[4].metric("Build time", f"{rr.get('elapsed_time', 0):.1f}s", border=True)
    st.caption(f"{n_pass} of {len(tests)} tests passed ({int((tests.type == 'unit_test').sum())} of them unit tests) "
               f"on {n_models} models. Models and exposures are not counted as tests; contracts are enforced "
               "when their models build.")
    st.dataframe(res.sort_values(["status", "type"]), hide_index=True, height=260)

st.subheader("Extractor accuracy (measured, not assumed)")
ev = read_json(build().evals / "salary_parser.json")
if ev:
    c = st.columns(3)
    c[0].metric("Salary parser precision", pct(ev["precision"]), border=True)
    c[1].metric("Recall (when pay is in the text)", pct(ev["recall_when_stated"]), border=True)
    c[2].metric("Labelled examples", f"{ev['n_postings_with_ats_salary']:,}", help="ATS structured pay = free labels",
                border=True)
hist = config.REPORTS_DIR / "evals" / "HISTORY.md"
if hist.exists():
    with st.expander("Evaluation history"):
        st.markdown(hist.read_text())

st.subheader("Data quality")
dq = q("""select count(*) as postings,
                 avg((country_code is null)::int) as missing_country,
                 avg((salary_mid_usd is null)::int) as missing_salary,
                 avg((role_family = 'other')::int) as unclassified_family,
                 avg(is_duplicate::int) as duplicates,
                 avg(is_evergreen::int) as evergreen
          from marts.fct_postings where is_open""")
st.dataframe(dq, hide_index=True, column_config={c: st.column_config.NumberColumn(format="percent")
                                                 for c in dq.columns if c != "postings"})
