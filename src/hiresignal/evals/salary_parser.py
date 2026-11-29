"""Evaluate the regex salary parser against ground truth we get for free.

Greenhouse (pay_input_ranges), Ashby (compensation) and Lever (salaryRange) publish *structured*
pay ranges. Many of the same postings also state the range in the description text. That gives a
labelled dataset of thousands of (text, true range) pairs at zero labelling cost.

Metrics
  * precision  - of postings where the parser returned a range, % matching the ATS range (+-2%)
  * recall     - of postings whose text demonstrably contains the ATS min amount, % where the parser
                 found the correct range (so we don't penalise postings that never state pay)
  * error taxonomy for every mismatch (currency / period / other-zone / magnitude / other)
"""

from __future__ import annotations

import json
import re

import duckdb
import pandas as pd

from hiresignal import config, lake

TOL = 0.02
OUT_DIR = config.REPORTS_DIR / "evals"


def _close(a: float, b: float, tol: float = TOL) -> bool:
    return a is not None and b is not None and abs(a - b) <= tol * max(abs(b), 1)


def _amount_in_text(amount: float, text: str) -> bool:
    """Does the text literally state this amount (as 150,000 / 150000 / 150k / 150.000)?"""
    if amount is None or not text:
        return False
    a = int(round(amount))
    forms = {f"{a:,}", str(a), f"{a:,}".replace(",", "."), f"{a:,}".replace(",", " ")}
    if a % 1000 == 0:
        forms |= {f"{a // 1000}k", f"{a // 1000}K"}
    if amount != a:  # hourly like 55.50
        forms.add(f"{amount:.2f}")
    return any(re.search(rf"(?<![\d.,]){re.escape(f)}(?![\d])", text) for f in forms)


def classify_error(r: pd.Series) -> str:
    if r.text_salary_currency != r.ats_salary_currency:
        return "currency"
    if r.text_salary_period != r.ats_salary_period:
        return "period"
    ratio = (r.text_salary_max or 0) / (r.ats_salary_max or 1)
    if ratio > 50 or ratio < 0.02:
        return "magnitude"
    if r.ats_salary_ranges_n > 1:
        return "other_zone"  # posting lists several geo ranges; we picked a different one
    return "other"


def run() -> dict:
    p = lake.sql_path(lake.glob("postings_enriched", "silver"))
    df = duckdb.sql(
        f"""
        select content_hash, source, company_key, title, description_text,
               ats_salary_min, ats_salary_max, ats_salary_currency, ats_salary_period, ats_salary_ranges_n,
               text_salary_min, text_salary_max, text_salary_currency, text_salary_period, text_salary_snippet
        from read_parquet({p})
        where extractor_version = '{config.EXTRACTOR_VERSION}' and ats_salary_max is not null and is_listed
        """
    ).df()
    df["parsed"] = df.text_salary_max.notna()
    df["match"] = [
        bool(r.parsed) and _close(r.text_salary_min, r.ats_salary_min) and _close(r.text_salary_max, r.ats_salary_max)
        and r.text_salary_currency == r.ats_salary_currency
        for r in df.itertuples()
    ]
    df["stated_in_text"] = [_amount_in_text(r.ats_salary_min, r.description_text) for r in df.itertuples()]

    parsed = df[df.parsed]
    stated = df[df.stated_in_text]
    mism = parsed[~parsed.match].copy()
    mism["error_type"] = mism.apply(classify_error, axis=1)

    by_source = (
        df.groupby("source")
        .apply(lambda g: pd.Series({
            "n_with_ats_salary": len(g),
            "stated_in_text_pct": round(g.stated_in_text.mean(), 4),
            "precision": round(g[g.parsed].match.mean(), 4) if g.parsed.any() else None,
            "recall_when_stated": round(g[g.stated_in_text].match.mean(), 4) if g.stated_in_text.any() else None,
        }), include_groups=False)
        .reset_index()
        .to_dict(orient="records")
    )
    metrics = {
        "extractor_version": config.EXTRACTOR_VERSION,
        "n_postings_with_ats_salary": int(len(df)),
        "n_parser_returned_range": int(len(parsed)),
        "n_ats_amount_stated_in_text": int(len(stated)),
        "precision": round(float(parsed.match.mean()), 4) if len(parsed) else None,
        "recall_when_stated": round(float(stated.match.mean()), 4) if len(stated) else None,
        "error_types": mism.error_type.value_counts().to_dict(),
        "by_source": by_source,
        "tolerance": TOL,
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "salary_parser.json").write_text(json.dumps(metrics, indent=2, default=str))
    cols = ["source", "company_key", "title", "ats_salary_min", "ats_salary_max", "ats_salary_currency",
            "ats_salary_period", "ats_salary_ranges_n", "text_salary_min", "text_salary_max",
            "text_salary_currency", "text_salary_period", "error_type", "text_salary_snippet"]
    mism[cols].head(200).to_csv(OUT_DIR / "salary_parser_mismatches.csv", index=False)
    print(json.dumps({k: v for k, v in metrics.items() if k != "by_source"}, indent=2))
    for row in by_source:
        print("  ", row)
    return metrics


if __name__ == "__main__":
    run()
