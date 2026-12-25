"""Time-to-close survival analysis (Kaplan-Meier per role family).

Two things are hidden from us, and ignoring either gives wrong numbers:

  * Still-open postings are *right-censored*: we know they have lasted at least N days, not how long they will last.
    Averaging only closed postings would favour fast closes.
  * Postings that were already open when tracking began are *left-truncated*: a job first seen at age 200 days tells us
    nothing about its first 200 days, and similar jobs that closed sooner were never seen at all. Each posting is
    therefore counted as "at risk" only from the age at which we first saw it (`entry`). Without this the median
    time-to-close came out at 274 days instead of 57 (ADR 0013), because the old survivors swamp the young ones.

A posting whose whole board vanished is censored too: the page went away, not necessarily the job. Evergreen
requisitions (open > 1 year) are excluded. Until there are enough closures the step reports its status instead of
publishing noise.
"""

from __future__ import annotations

import math

import pandas as pd
from lifelines import KaplanMeierFitter

MIN_EVENTS = 30
COLUMNS = ["day", "survival_prob", "ci_low", "ci_high", "role_family", "median_days_to_close", "n_postings", "n_closed"]
MIN_AT_RISK = 20  # a curve step resting on fewer postings than this is noise, so curves start and stop there


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """One row per posting: age when first seen (`entry`), age when last known (`duration`), and whether it closed."""
    d = df[(~df["is_evergreen"]) & df["days_listed"].notna()].copy()
    listed = pd.to_datetime(d["published_at"], utc=True).fillna(pd.to_datetime(d["first_seen_at"], utc=True))
    first_seen = pd.to_datetime(d["first_seen_at"], utc=True)
    d["entry"] = ((first_seen - listed).dt.total_seconds() / 86400).clip(lower=0)
    d["event"] = d["closed_reason"].eq("delisted")
    end = pd.to_datetime(d["closed_detected_at"].where(d["event"], d["last_seen_at"]), utc=True)
    d["duration"] = ((end - listed).dt.total_seconds() / 86400).clip(lower=0)
    return d[d["duration"] > d["entry"]]  # seen once and never again checked: no time at risk, so no information


def fit_curve(g: pd.DataFrame) -> tuple[pd.DataFrame, float | None] | None:
    """Kaplan-Meier with delayed entry, over the ages where at least MIN_AT_RISK postings are being watched.

    Returns the curve and its median (None if fewer than half have closed by the end of the curve).
    """
    ages = sorted(g.loc[g["event"], "duration"].unique())
    solid = [t for t in ages if ((g["entry"] < t) & (g["duration"] >= t)).sum() >= MIN_AT_RISK]
    if not solid:
        return None
    lo, hi = solid[0], solid[-1]
    h = g[(g["duration"] >= lo) & (g["entry"] < hi)]
    h = h.assign(event=h["event"] & (h["duration"] <= hi), duration=h["duration"].clip(upper=hi),
                 entry=h["entry"].where(h["entry"] >= lo, 0.0))
    kmf = KaplanMeierFitter().fit(h["duration"], event_observed=h["event"], entry=h["entry"])
    ci = kmf.confidence_interval_
    curve = pd.DataFrame({"day": kmf.survival_function_.index.astype(float),
                          "survival_prob": kmf.survival_function_.iloc[:, 0].to_numpy(),
                          "ci_low": ci.iloc[:, 0].to_numpy(), "ci_high": ci.iloc[:, 1].to_numpy()})
    median = float(kmf.median_survival_time_)
    return curve, (median if math.isfinite(median) else None)


def fit_survival(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    d = prepare(df)
    status = {"n_postings": int(len(d)), "n_closed_events": int(d["event"].sum()), "min_events": MIN_EVENTS}
    curves, medians = [], {}
    for fam, g in [("all_data_ai", d), *d.groupby("role_family")]:
        res = fit_curve(g) if g["event"].sum() >= MIN_EVENTS else None
        if res is None:
            continue
        curve, median = res
        medians[fam] = None if median is None else round(median, 1)
        curves.append(curve.assign(role_family=fam, median_days_to_close=median,
                                   n_postings=len(g), n_closed=int(g["event"].sum())))
    status["published"] = bool(curves)
    if curves:
        status["median_days_to_close"] = medians
    else:
        status["message"] = (f"Only {status['n_closed_events']} closures observed so far; survival curves are "
                             f"published once {MIN_EVENTS}+ closures accumulate (a few days of daily runs).")
    out = pd.concat(curves, ignore_index=True) if curves else pd.DataFrame(columns=COLUMNS)
    return out, status
