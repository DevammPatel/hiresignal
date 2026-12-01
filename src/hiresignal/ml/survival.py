"""Time-to-close survival analysis (Kaplan-Meier per role family).

A posting that is still open is *right-censored*: we know it has lasted at least N days, not how
long it will last. Averaging only closed postings would be biased toward fast closes; Kaplan-Meier
uses censored postings correctly. Evergreen requisitions (open > 1 year) are excluded.

Needs accumulated history: closures only appear after several daily runs. Until there are enough
events the step reports its status instead of publishing noise.
"""

from __future__ import annotations

import pandas as pd
from lifelines import KaplanMeierFitter

MIN_EVENTS = 30


def fit_survival(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    d = df[(~df["is_evergreen"]) & df["days_listed"].notna()].copy()
    d["event"] = d["closed_detected_at"].notna()
    d["duration"] = d["days_listed"].clip(lower=0) + 0.5
    status = {"n_postings": int(len(d)), "n_closed_events": int(d["event"].sum()), "min_events": MIN_EVENTS}
    curves = []
    for fam, g in [("all_data_ai", d), *d.groupby("role_family")]:
        if g["event"].sum() < MIN_EVENTS:
            continue
        kmf = KaplanMeierFitter().fit(g["duration"], event_observed=g["event"], label=fam)
        sf = kmf.survival_function_.reset_index()
        sf.columns = ["day", "survival_prob"]
        sf["role_family"] = fam
        sf["median_days_to_close"] = kmf.median_survival_time_
        curves.append(sf)
    status["published"] = bool(curves)
    if not curves:
        status["message"] = (f"Only {status['n_closed_events']} closures observed so far; survival curves are "
                             f"published once {MIN_EVENTS}+ closures accumulate (a few days of daily runs).")
    out = pd.concat(curves) if curves else pd.DataFrame(columns=["day", "survival_prob", "role_family",
                                                                 "median_days_to_close"])
    return out, status
