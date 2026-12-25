import altair as alt
import pandas as pd
import streamlit as st
from hs_ui import BLUE, BLUE_PALE, FAMILY_LABELS, ORANGE, caveat, fam, has_column, hbar, needs_next_build, q

st.title("Trends")
if not has_column("marts.mart_skill_weekly", "week_start") or not has_column("ml.survival_curves", "ci_low"):
    needs_next_build()

FAMILIES = [f for f in FAMILY_LABELS if f != "other_tech_and_business"]
f = st.segmented_control("Role family", FAMILIES, format_func=fam, default="all_data_ai") or "all_data_ai"

d = q("""select day, sum(open_postings) as open, sum(new_postings) as new, sum(closed_postings) as closed
         from marts.mart_market_daily where is_data_ai and (? = 'all_data_ai' or role_family = ?)
         group by 1 order by 1""", (f, f))
if len(d) < 2:
    needs_next_build()
last, first = d.iloc[-1], d.iloc[0]
week = d[d.day > last.day - pd.Timedelta(7, unit="D")]

c = st.columns(4)
c[0].metric("Open now", f"{int(last.open):,}", f"{int(last.open - first.open):+,} since {first.day:%b %d}", border=True)
c[1].metric("New, last 7 days", f"{int(week.new.sum()):,}", border=True)
c[2].metric("Closed, last 7 days", f"{int(week.closed.sum()):,}", border=True)

curves = q("""select day, survival_prob, ci_low, ci_high, median_days_to_close, n_postings, n_closed
              from ml.survival_curves where role_family = ? order by day""", (f,))
med = curves.median_days_to_close.iloc[0] if len(curves) else None
c[3].metric("Typical time to close", f"{med:.0f} days" if med is not None and med == med else "—", border=True,
            help="Half of postings are taken down within this many days of being published")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Open postings")
    st.altair_chart(
        alt.Chart(d, height=260).mark_line(color=BLUE, strokeWidth=2, point=alt.OverlayMarkDef(size=40, color=BLUE)).encode(
            x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %d", tickCount=6)),
            y=alt.Y("open:Q", title="Open postings", scale=alt.Scale(zero=False), axis=alt.Axis(tickCount=5)),
            tooltip=[alt.Tooltip("day:T", format="%a %b %d"), alt.Tooltip("open:Q", format=",", title="Open")]),
        width="stretch")
    st.caption("The axis doesn't start at zero, so small moves look bigger than they are.")
with right:
    st.subheader("New and closed each day")
    flow = d.iloc[1:].assign(closed=lambda x: -x.closed).melt("day", ["new", "closed"], "kind", "n")
    flow["count"] = flow.n.abs()
    flow["kind"] = flow.kind.map({"new": "New", "closed": "Closed"})
    st.altair_chart(
        alt.Chart(flow, height=260).mark_bar(size=9).encode(
            x=alt.X("day:T", title=None, axis=alt.Axis(format="%b %d", tickCount=6)),
            y=alt.Y("n:Q", title="Closed (down) · new (up)", axis=alt.Axis(labelExpr="format(abs(datum.value), ',')")),
            color=alt.Color("kind:N", title=None, scale=alt.Scale(domain=["New", "Closed"], range=[BLUE, ORANGE]),
                            legend=alt.Legend(orient="top")),
            tooltip=[alt.Tooltip("day:T", format="%a %b %d"), "kind:N", alt.Tooltip("count:Q", format=",")]),
        width="stretch")
    st.caption("Days without a run show up as a gap, and their changes land on the next run. Hiring pages barely "
               "move at weekends.")

st.subheader("How long postings stay up")
if curves.empty:
    st.info(f"Not enough {fam(f).lower()} postings have closed yet to draw this.")
else:
    left, right = st.columns([3, 2], gap="large")
    with left:
        base = alt.Chart(curves, height=300).encode(x=alt.X("day:Q", title="Days since published"))
        tip = [alt.Tooltip("day:Q", format=".0f", title="Days"), alt.Tooltip("survival_prob:Q", format=".0%", title="Still open"),
               alt.Tooltip("ci_low:Q", format=".0%", title="95% low"), alt.Tooltip("ci_high:Q", format=".0%", title="95% high")]
        y = alt.Y("survival_prob:Q", title="Share still open", axis=alt.Axis(format=".0%"), scale=alt.Scale(domain=[0, 1]))
        st.altair_chart(
            base.mark_area(color=BLUE_PALE, opacity=0.5, interpolate="step-after").encode(y="ci_low:Q", y2="ci_high:Q")
            + base.mark_line(color=BLUE, strokeWidth=2, interpolate="step-after").encode(y=y, tooltip=tip), width="stretch")
        st.caption(f"From {int(curves.n_postings.iloc[0]):,} postings, {int(curves.n_closed.iloc[0]):,} of which closed. "
                   "Shaded: 95% interval. Closed means taken down, not necessarily filled.")
    with right:
        m = q("""select distinct role_family, median_days_to_close as days from ml.survival_curves
                 where median_days_to_close is not null and role_family != 'all_data_ai'""")
        if len(m):
            m["family"] = m.role_family.map(fam)
            st.altair_chart(hbar(m, "days", "family", value_title="Median days to close", height=300), width="stretch")

st.subheader("Skills on the move")
s = q("""with w as (select min(week_start) a, max(week_start) b from marts.mart_skill_weekly)
         select n.skill_name, o.share_of_postings as before, n.share_of_postings as now, n.n_postings,
                n.share_of_postings - o.share_of_postings as change, w.a, w.b
         from w join marts.mart_skill_weekly n on n.week_start = w.b
         join marts.mart_skill_weekly o on o.week_start = w.a and o.role_family = n.role_family and o.skill_id = n.skill_id
         where n.role_family = ? and greatest(n.n_postings, o.n_postings) >= 20""", (f,))
if s.empty or s.a.iloc[0] == s.b.iloc[0]:
    st.info("Needs at least two weeks of data and 20 postings per skill.")
else:
    s = s.reindex(s.change.abs().sort_values(ascending=False).index).head(12).sort_values("change", ascending=False)
    s["change"] *= 100
    st.dataframe(s[["skill_name", "before", "now", "change", "n_postings"]], hide_index=True, column_config={
        "skill_name": "Skill",
        "before": st.column_config.NumberColumn(f"Week of {s.a.iloc[0]:%b %d}", format="percent"),
        "now": st.column_config.NumberColumn(f"Week of {s.b.iloc[0]:%b %d}", format="percent"),
        "change": st.column_config.NumberColumn("Change (points)", format="%+.1f"),
        "n_postings": st.column_config.NumberColumn("Postings now")})
    st.caption("Share of open postings that ask for the skill, first week tracked against the latest. Most postings are "
               "the same in both, so changes under about two points are usually a few jobs opening or closing.")
caveat()
