"""Shared UI plumbing: warehouse connection, cached queries, labels and chart helpers.

Chart conventions (dataviz method): one blue hue for single-series magnitude, horizontal bars for
ranked categories, a single-hue range plot for salary bands, tooltips on every mark, no dual axes.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

try:
    import hiresignal  # noqa: F401
except ModuleNotFoundError:  # hosted app: dependencies are installed, the package itself isn't
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hiresignal import builds  # noqa: E402
from hiresignal.llm.sql_agent import readonly_connection  # noqa: E402

BLUE, BLUE_MID, BLUE_LIGHT, BLUE_PALE = "#2a78d6", "#5598e7", "#86b6ef", "#b7d3f6"
ORANGE = "#eb6834"  # only for "closed" next to "new"; the two also point in opposite directions

FAMILY_LABELS = {
    "all_data_ai": "All data & AI roles",
    "data_engineering": "Data engineering",
    "analytics_engineering": "Analytics engineering",
    "data_science": "Data science",
    "data_analysis": "Data analysis",
    "ml_engineering": "ML engineering",
    "ai_engineering": "AI engineering",
    "research_science": "Research science",
    "other_tech_and_business": "All other roles",
}
SENIORITY = ["intern", "junior", "mid", "senior", "staff", "principal", "manager", "director", "executive"]
DATA_FAMILIES = [k for k in FAMILY_LABELS if k not in ("all_data_ai", "other_tech_and_business")]


def fam(x: str) -> str:
    return FAMILY_LABELS.get(x, str(x).replace("_", " ").capitalize())


@st.cache_resource(ttl=3600, show_spinner="Loading the latest data…")
def build() -> builds.Build:
    """Re-checked hourly, so the app picks up each day's new build without a restart."""
    try:
        return builds.current()
    except Exception as e:  # noqa: BLE001 - offline and nothing downloaded yet
        st.error(f"Couldn't load the data ({type(e).__name__}). Try again in a minute, or build it locally with "
                 "`uv run hiresignal run`.")
        st.stop()


@st.cache_resource(max_entries=2, show_spinner=False)
def _con(revision: str, path: str) -> duckdb.DuckDBPyConnection:
    return readonly_connection(Path(path))


def cursor() -> duckdb.DuckDBPyConnection:
    b = build()
    return _con(b.revision, str(b.warehouse)).cursor()  # one cursor per call = thread-safe under Streamlit's threads


@st.cache_data(ttl=3600, max_entries=500, show_spinner=False)
def _q(revision: str, sql: str, params: tuple | None) -> pd.DataFrame:
    return cursor().execute(sql, list(params or ())).df()


def q(sql: str, params: tuple | None = None) -> pd.DataFrame:
    return _q(build().revision, sql, params)


def has_column(table: str, column: str) -> bool:
    """New pages can go live before the first build that has their tables."""
    schema, name = table.split(".")
    return not q("select 1 from information_schema.columns where table_schema = ? and table_name = ? "
                 "and column_name = ?", (schema, name, column)).empty


def needs_next_build() -> None:
    st.info("This page fills in after the next daily build.")
    st.stop()


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def money(x) -> str:
    return "—" if x is None or pd.isna(x) else f"${x / 1000:,.0f}k"


def pct(x) -> str:
    return "—" if x is None or pd.isna(x) else f"{x:.0%}"


def hbar(df: pd.DataFrame, value: str, label: str, *, value_title: str, fmt: str = ",.0f",
         tooltip: list | None = None, height: int | None = None, sort: str = "-x") -> alt.Chart:
    h = height or max(150, 28 * len(df))
    return (
        alt.Chart(df, height=h)
        .mark_bar(color=BLUE, cornerRadiusEnd=4, size=16)
        .encode(
            x=alt.X(f"{value}:Q", title=value_title, axis=alt.Axis(format=fmt, grid=True, tickCount=5)),
            y=alt.Y(f"{label}:N", sort=sort, title=None,
                    axis=alt.Axis(labelLimit=260, labelOverlap=False, labelFontSize=12)),
            tooltip=tooltip or [alt.Tooltip(f"{label}:N"), alt.Tooltip(f"{value}:Q", format=fmt)],
        )
    )


def salary_ranges(df: pd.DataFrame, label: str, *, height: int | None = None,
                  sort_by: str | list[str] | None = "p50_usd") -> alt.Chart:
    """p10-p90 whisker, p25-p75 band, median dot: one hue, three steps (lighter = wider interval).
    sort_by: a column (descending) or an explicit category order (e.g. the seniority ladder)."""
    h = height or max(150, 34 * len(df))
    sort = sort_by if isinstance(sort_by, list) else (
        alt.EncodingSortField(sort_by, order="descending") if sort_by else None)
    tip = [alt.Tooltip(f"{label}:N", title="Group"), alt.Tooltip("n_postings:Q", title="Postings with pay"),
           alt.Tooltip("p10_usd:Q", title="10th pct", format="$,.0f"),
           alt.Tooltip("p25_usd:Q", title="25th pct", format="$,.0f"),
           alt.Tooltip("p50_usd:Q", title="Median", format="$,.0f"),
           alt.Tooltip("p75_usd:Q", title="75th pct", format="$,.0f"),
           alt.Tooltip("p90_usd:Q", title="90th pct", format="$,.0f")]
    base = alt.Chart(df, height=h).encode(
        y=alt.Y(f"{label}:N", sort=sort, title=None, axis=alt.Axis(labelLimit=260, labelOverlap=False, labelFontSize=12)))
    whisker = base.mark_rule(color=BLUE_PALE, strokeWidth=2).encode(
        x=alt.X("p10_usd:Q", title="Annual salary (USD)", axis=alt.Axis(format="$,.0s", tickCount=6)),
        x2="p90_usd:Q", tooltip=tip)
    band = base.mark_rule(color=BLUE_LIGHT, strokeWidth=10, strokeCap="round").encode(
        x="p25_usd:Q", x2="p75_usd:Q", tooltip=tip)
    mid = base.mark_point(color=BLUE, filled=True, size=110, opacity=1, stroke="white", strokeWidth=2).encode(
        x="p50_usd:Q", tooltip=tip)
    return whisker + band + mid


def resume_input(height: int) -> str:
    """Upload or paste. A resume entered on the home page is still there on the matcher page."""
    up = st.file_uploader("Upload your resume (PDF or .txt)", type=["pdf", "txt"], max_upload_size=10)
    text = st.session_state.get("resume", "")
    if up is not None and up.name.lower().endswith(".pdf"):
        from pypdf import PdfReader

        text = "\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(up.getvalue())).pages)
    elif up is not None:
        text = up.getvalue().decode("utf-8", errors="ignore")
    return st.text_area("…or paste it", value=text, height=height,
                        placeholder="Data Engineer with 3 years of experience in Python, SQL, Airflow, dbt, Snowflake…")


def long_enough(resume: str) -> bool:
    """The match buttons stay clickable: a greyed-out one only wakes up after clicking elsewhere on the page."""
    if len(resume.strip()) >= 40:
        return True
    st.warning("Upload your resume or paste a few lines about your experience first.")
    return False


def caveat() -> None:
    st.caption(
        "Sample: ~260 tech companies that publish jobs via Greenhouse, Lever or Ashby, plus Hacker News "
        "'Who is hiring'. It over-represents US scale-ups and AI labs and under-represents enterprises "
        "using Workday/Taleo, so read numbers as *this* segment of the market, not all jobs."
    )
