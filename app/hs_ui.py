"""Shared UI plumbing: warehouse connection, cached queries, labels and chart helpers.

Chart conventions (dataviz method): one blue hue for single-series magnitude, horizontal bars for
ranked categories, a single-hue range plot for salary bands, tooltips on every mark, no dual axes.
"""

from __future__ import annotations

import json
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

from hiresignal import config

BLUE, BLUE_MID, BLUE_LIGHT, BLUE_PALE = "#2a78d6", "#5598e7", "#86b6ef", "#b7d3f6"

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


def ensure_warehouse() -> None:
    """Locally the pipeline builds the warehouse; in the cloud we pull the latest build from HF Hub."""
    if config.WAREHOUSE_PATH.exists():
        return
    if config.HF_DATASET_REPO:
        from huggingface_hub import hf_hub_download

        with st.spinner("Downloading the latest warehouse build..."):
            for remote, local in (("warehouse/hiresignal.duckdb", config.WAREHOUSE_PATH),
                                  ("artifacts/salary_model.joblib", config.ARTIFACTS_DIR / "salary_model.joblib")):
                p = hf_hub_download(config.HF_DATASET_REPO, remote, repo_type="dataset", token=config.HF_TOKEN or None)
                local.parent.mkdir(parents=True, exist_ok=True)
                Path(local).write_bytes(Path(p).read_bytes())
        return
    st.error("No warehouse found. Run the pipeline first:  `uv run hiresignal run`")
    st.stop()


@st.cache_resource
def _con() -> duckdb.DuckDBPyConnection:
    ensure_warehouse()
    return duckdb.connect(str(config.WAREHOUSE_PATH), read_only=True)


def cursor() -> duckdb.DuckDBPyConnection:
    return _con().cursor()  # one cursor per call = thread-safe under Streamlit's threads


@st.cache_data(ttl=900, show_spinner=False)
def q(sql: str, params: tuple | None = None) -> pd.DataFrame:
    return cursor().execute(sql, list(params or ())).df()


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


def caveat() -> None:
    st.caption(
        "Sample: ~270 tech companies that publish jobs via Greenhouse, Lever or Ashby, plus Hacker News "
        "'Who is hiring'. It over-represents US scale-ups and AI labs and under-represents enterprises "
        "using Workday/Taleo, so read numbers as *this* segment of the market, not all jobs."
    )
