"""Train + evaluate every model and write results into the warehouse `ml` schema."""

from __future__ import annotations

import json
import time

import duckdb
import joblib
import pandas as pd

from hiresignal import config
from hiresignal.ml.archetypes import fit_archetypes
from hiresignal.ml.salary_model import (
    SalaryModel,
    conformal_check,
    cross_validate,
    grouped_permutation_importance,
)
from hiresignal.ml.survival import fit_survival

EVAL_DIR = config.REPORTS_DIR / "evals"


def _load(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    return con.execute(
        """select posting_key, company_key, title, role_family, is_data_ai, seniority, region, country_code,
                  metro, workplace_type, is_remote::int as is_remote, years_experience_min, n_skills, skills,
                  salary_mid_usd, salary_source, days_listed, published_at, first_seen_at, last_seen_at,
                  closed_detected_at, closed_reason, is_evergreen, is_open
           from marts.fct_postings
           where not is_duplicate and source != 'hackernews'"""
    ).df()


def _write(con, name: str, df: pd.DataFrame) -> None:
    con.register("_tmp", df)
    con.execute(f"create or replace table ml.{name} as select * from _tmp")
    con.unregister("_tmp")


def run_all() -> dict:
    t0 = time.time()
    config.ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(config.WAREHOUSE_PATH))
    con.execute("create schema if not exists ml")
    df = _load(con)
    summary: dict = {}

    # ---------------- salary model -------------------------------------------------------------
    train = df[df["salary_mid_usd"].notna()].reset_index(drop=True)
    cv, oof = cross_validate(train)
    conf = conformal_check(train, oof)
    cv["model"].update({k: v for k, v in conf.items() if k != "conformal_q_full"})
    summary["salary_model"] = {"n_train": int(len(train)), "n_companies": int(train["company_key"].nunique()),
                               "cv": "GroupKFold(5) by company", **cv}
    final = SalaryModel().fit(train)
    final.conformal_q = conf["conformal_q_full"]
    joblib.dump(final, config.ARTIFACTS_DIR / "salary_model.joblib")
    imp = grouped_permutation_importance(final, train.sample(min(4000, len(train)), random_state=0))
    summary["salary_model"]["feature_group_importance"] = imp.to_dict(orient="records")
    _write(con, "salary_feature_importance", imp)

    open_df = df[df["is_open"]].reset_index(drop=True)
    pred = final.predict(open_df)
    preds = pd.concat([open_df[["posting_key", "salary_mid_usd"]], pred.round(-2)], axis=1)
    preds["has_disclosed_salary"] = preds["salary_mid_usd"].notna()
    _write(con, "salary_predictions", preds.drop(columns=["salary_mid_usd"]))
    oof_out = pd.concat([train[["posting_key", "company_key", "role_family", "seniority", "salary_mid_usd"]],
                         oof[["p10", "p50", "p90"]].round(-2)], axis=1)
    _write(con, "salary_oof_predictions", oof_out)

    # ---------------- archetypes ---------------------------------------------------------------
    names = dict(con.execute("select skill_id, skill_name from marts.dim_skills").fetchall())
    da = df[df["is_open"] & df["is_data_ai"]]
    arche, assign, meta = fit_archetypes(da, names, k=10)
    _write(con, "skill_archetypes", arche)
    _write(con, "posting_archetypes", assign)
    mix = assign.merge(da[["posting_key", "role_family"]], on="posting_key")
    mix = mix.groupby(["archetype_id", "role_family"]).size().rename("n").reset_index()
    _write(con, "archetype_role_mix", mix)
    summary["archetypes"] = {**meta, "archetypes": arche[["archetype_id", "label", "n_postings"]]
                             .to_dict(orient="records")}

    # ---------------- survival -----------------------------------------------------------------
    curves, status = fit_survival(df[df["is_data_ai"]])
    _write(con, "survival_curves", curves)
    summary["survival"] = status

    con.close()
    summary["runtime_s"] = round(time.time() - t0, 1)
    (EVAL_DIR / "ml_summary.json").write_text(json.dumps(summary, indent=2, default=str))
    m, b = summary["salary_model"]["model"], summary["salary_model"]["baseline_family_x_seniority_median"]
    print(f"salary model: MdAPE {m['median_ape']:.1%} (baseline {b['median_ape']:.1%}), "
          f"within 20% {m['within_20pct']:.1%}, raw PI80 coverage {m['pi80_coverage']:.1%} -> conformal "
          f"{m['conformal_pi80_coverage']:.1%} (width ${m['conformal_pi80_median_width_usd']:,.0f}), "
          f"R2(log) {m['r2_log']:.3f} | n={len(train):,} | {summary['runtime_s']}s")
    print("importance:", [(r["feature_group"], round(r["mdape_increase"], 4))
                          for r in summary["salary_model"]["feature_group_importance"]])
    print("archetypes:", [a["label"] for a in summary["archetypes"]["archetypes"]])
    print("survival:", status)
    return summary
