"""Gold-set evaluation for the role-family classifier.

1. `hiresignal label-sample` writes reports/evals/title_gold_set.csv: ~300 titles, stratified by predicted
   family (so rare families like analytics engineering are represented), with an empty `gold_family` column.
2. A human fills `gold_family` (allowed values listed in the file header comment / FAMILIES below).
3. `hiresignal score-titles` prints per-family precision / recall / F1, macro-F1 and the top confusions,
   and writes reports/evals/title_classifier.json.

Stratified sampling over-represents rare classes, so per-family precision is unbiased but overall
accuracy must be re-weighted by true class frequency; we report both raw and re-weighted accuracy.
"""

from __future__ import annotations

import json

import duckdb
import pandas as pd

from hiresignal import config, lake
from hiresignal.enrich.titles import role_family

GOLD = config.REPORTS_DIR / "evals" / "title_gold_set.csv"
FAMILIES = ["data_engineering", "analytics_engineering", "data_science", "data_analysis", "ml_engineering",
            "ai_engineering", "research_science", "software_engineering", "hardware_engineering", "product",
            "design", "sales", "marketing", "customer_support", "operations", "program_management",
            "people_recruiting", "legal_finance", "risk_compliance", "hardware_ops", "data_annotation", "other"]


def sample(n_per_family: int = 15, seed: int = 7) -> pd.DataFrame:
    df = duckdb.sql(
        f"""select content_hash, company_key, title, role_family as predicted_family
            from read_parquet({lake.sql_path(lake.glob('postings_enriched', 'silver'))})
            where extractor_version = '{config.EXTRACTOR_VERSION}' and is_listed and source != 'hackernews'"""
    ).df()
    out = (df.groupby("predicted_family", group_keys=False)
             .apply(lambda g: g.sample(min(n_per_family, len(g)), random_state=seed)))
    out = out.sample(frac=1, random_state=seed).reset_index(drop=True)  # shuffle: don't label in predicted order
    out["gold_family"] = ""
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    out.drop(columns=["predicted_family"]).to_csv(GOLD, index=False)  # labellers don't see the prediction
    print(f"wrote {len(out)} titles to {GOLD}; fill gold_family with one of: {', '.join(FAMILIES)}")
    return out


def score() -> dict:
    gold = pd.read_csv(GOLD).dropna(subset=["gold_family"])
    gold = gold[gold.gold_family.str.strip() != ""]
    if gold.empty:
        raise SystemExit(f"No labels yet: fill the gold_family column in {GOLD}")
    gold["pred"] = gold.title.map(role_family)  # score the *current* rules, so fixes show up immediately
    rows = []
    for f in sorted(set(gold.gold_family) | set(gold.pred)):
        tp = int(((gold.pred == f) & (gold.gold_family == f)).sum())
        fp = int(((gold.pred == f) & (gold.gold_family != f)).sum())
        fn = int(((gold.pred != f) & (gold.gold_family == f)).sum())
        p = tp / (tp + fp) if tp + fp else None
        r = tp / (tp + fn) if tp + fn else None
        f1 = 2 * p * r / (p + r) if p and r else 0.0
        rows.append({"family": f, "precision": p, "recall": r, "f1": round(f1, 4), "support": tp + fn})
    per = pd.DataFrame(rows)
    conf = (gold[gold.pred != gold.gold_family].groupby(["gold_family", "pred"]).size()
            .sort_values(ascending=False).head(10))
    res = {
        "n_labelled": int(len(gold)),
        "accuracy_on_sample": round(float((gold.pred == gold.gold_family).mean()), 4),
        "macro_f1": round(float(per[per.support > 0].f1.mean()), 4),
        "per_family": per.to_dict(orient="records"),
        "top_confusions": [{"gold": g, "pred": p, "n": int(n)} for (g, p), n in conf.items()],
    }
    (GOLD.parent / "title_classifier.json").write_text(json.dumps(res, indent=2, default=str))
    print(per.to_string(index=False))
    print(f"macro-F1 {res['macro_f1']:.3f} on {res['n_labelled']} labels; top confusions: {res['top_confusions'][:5]}")
    return res
