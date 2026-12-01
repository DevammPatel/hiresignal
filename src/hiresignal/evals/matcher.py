"""Offline evaluation of the resume matcher's ranking. No hand labels needed.

Queries
  * Stand-in resumes: every company-board posting in the index with at least 6 recognised skills. There is no
    sampling: a 40-per-family sample reshuffled whenever one posting entered or left a family, which on its own
    moved family numbers by up to 7 points between runs (ADR 0011). A stand-in's skills are read the way the app
    reads a resume (`ml.posting_embeddings.resume_skills`, recorded by `embed`). Every posting from the query's
    company is removed from the candidates, so a query can't find itself or its sibling postings.
  * Hand-written resumes: one short, invented resume per role family (RESUMES below).
Relevance: a result in the query's role family scores 2, one in an adjacent family 1, anything else 0.
All methods re-order the same N_CANDIDATES nearest postings, so only the score differs:
  semantic  meaning only (baseline: does the skill term help at all?)
  coverage  0.65 meaning + 0.35 share of the posting's listed skills the resume has (first version)
  dice      0.8 meaning + 0.2 F1 of that share and the share of the resume's skills the posting uses (current)
Metrics over the top 10: same-family precision, nDCG, share of thin results (postings listing at most
2 skills) and the mean number of the query's skills each result shares. Headline numbers weigh each role family
the same (the mean of the family means), so the biggest family can't drown out the others; `all_queries` weighs
each query the same. Paired differences come with a bootstrap 95% interval that resamples within each family.

Two builds (`compare`, CLI `evaluate-matcher --baseline PATH`): a warehouse saved with `hiresignal snapshot`
before a change and the current one answer the same queries, each with its own postings, skills, vectors and
resume-side skills, ranked by the current scoring code. Two runs' headline numbers are not a comparison: a
change to the skill list also changes which postings qualify as queries.
"""

from __future__ import annotations

import json
import math
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from hiresignal import config
from hiresignal.enrich.skills import extract_skills
from hiresignal.matching.matcher import METHODS, N_CANDIDATES, QUERY_PREFIX, embed, rank_candidates

K = 10
THIN = 2
MIN_QUERY_SKILLS = 6
METRICS = ("same_family_p", "ndcg", "thin_share", "mean_matched")
OUT = config.REPORTS_DIR / "evals" / "matcher.json"
COMPARE_OUT = config.REPORTS_DIR / "evals" / "matcher_compare.json"
ADJACENT = {frozenset(pair) for pair in [
    ("data_engineering", "analytics_engineering"), ("analytics_engineering", "data_analysis"),
    ("data_analysis", "data_science"), ("data_science", "ml_engineering"), ("data_science", "research_science"),
    ("ml_engineering", "ai_engineering"), ("ml_engineering", "research_science"),
    ("ai_engineering", "research_science"),
]}
METHOD_NOTES = {"dice": "0.8 meaning + 0.2 Dice skill fit (current)",
                "coverage": "0.65 meaning + 0.35 share of the posting's listed skills the resume has (first version)",
                "semantic": "meaning only (baseline)"}
LABELS = {"same_family_p": "same-family precision@10", "ndcg": "nDCG@10",
          "thin_share": "thin results in top 10", "mean_matched": "skills shared per result"}

# Invented resumes, one per role family, written the way people describe their own work.
RESUMES = {
    "data_engineering": (
        "Data Engineer with 4 years of experience building batch and streaming pipelines. Python and SQL every "
        "day; Apache Spark, Kafka and Airflow in production. Modelled warehouse tables with dbt on Snowflake and "
        "BigQuery, built change-data-capture ingestion from Postgres, added data quality checks and lineage, and "
        "managed AWS infrastructure (S3, Glue, Redshift) with Terraform. Cut pipeline cost 30% with partitioning "
        "and incremental models."
    ),
    "analytics_engineering": (
        "Analytics Engineer with 3 years of experience. Own the company dbt project (180 models with tests and "
        "documentation) on Snowflake, with Fivetran ingestion and a Looker semantic layer. Strong SQL and "
        "dimensional data modeling, Git and CI for analytics code. Defined core business metrics with finance "
        "and product teams and built self-serve dashboards in Looker and Tableau."
    ),
    "data_analysis": (
        "Data Analyst with 3 years in e-commerce. Write SQL daily, analyse data in Excel and Python (pandas), and "
        "build Tableau and Power BI dashboards. Designed and analysed A/B tests, ran cohort and funnel analyses, "
        "owned weekly KPI reporting and presented insights to stakeholders. Comfortable with statistics and "
        "data storytelling."
    ),
    "data_science": (
        "Data Scientist with 5 years of experience. Python (pandas, scikit-learn, statsmodels), SQL and R. Built "
        "churn prediction and demand forecasting models with XGBoost, ran causal inference studies and A/B "
        "testing programmes, and did feature engineering and model evaluation end to end. Presented results to "
        "product leadership and tracked experiments in MLflow."
    ),
    "ml_engineering": (
        "Machine Learning Engineer with 5 years of taking models to production. PyTorch and TensorFlow, Python, "
        "Docker and Kubernetes. Built model serving with FastAPI and Triton, training pipelines on Spark and Ray, "
        "feature stores, MLflow and Kubeflow pipelines on AWS SageMaker and GCP Vertex AI, plus drift "
        "monitoring and CI/CD for models."
    ),
    "ai_engineering": (
        "AI Engineer building LLM applications in Python and TypeScript. Retrieval-augmented generation (RAG) "
        "with LangChain and LlamaIndex, vector databases (Pinecone, pgvector), prompt engineering and LLM "
        "evaluation, AI agents with tool calling, and fine-tuning open models with Hugging Face. Shipped a "
        "customer-support assistant on hosted LLM APIs with a FastAPI backend."
    ),
    "research_science": (
        "Research Scientist with a PhD in machine learning and publications at NeurIPS and ICML on reinforcement "
        "learning and representation learning. Deep learning in PyTorch and JAX, large-scale distributed "
        "training on GPUs, transformers and diffusion models, careful experiments and ablations. Python, C++ "
        "and CUDA."
    ),
}


@dataclass
class Build:
    """One warehouse as the eval sees it: the matcher's index (open postings, ordered by posting_key)."""

    name: str
    df: pd.DataFrame
    vecs: np.ndarray
    names: dict[str, str]  # skill_id -> skill name, i.e. the build's taxonomy
    extractor_version: str
    model: str


def _gain(query_family: str, family: str) -> int:
    if family == query_family:
        return 2
    return 1 if frozenset((query_family, family)) in ADJACENT else 0


def _dcg(gains: list[int]) -> float:
    return sum(g / math.log2(i + 2) for i, g in enumerate(gains))


def load_build(path: Path, name: str = "current") -> Build:
    con = duckdb.connect(str(path), read_only=True)
    try:
        columns = {row[0] for row in con.execute("describe ml.posting_embeddings").fetchall()}
        if "resume_skills" not in columns:
            raise ValueError(
                f"{path.name} has no resume-side skills (ml.posting_embeddings.resume_skills): it was built before "
                "`embed` recorded them. Run `hiresignal embed` to update the current warehouse; a baseline has to "
                "be saved again with `hiresignal snapshot` from a build that has them.")
        df = con.execute(
            """select f.posting_key, f.title, f.company_name, f.company_key, f.role_family,
                      coalesce(f.metro, f.location_raw) as location, f.url, f.skills, e.resume_skills,
                      f.salary_min_usd, f.salary_max_usd, t.description_text, e.embedding
               from ml.posting_embeddings e join marts.fct_postings f using (posting_key)
               join marts.dim_posting_text t using (posting_key)
               where f.is_open and not f.is_duplicate
               order by f.posting_key"""
        ).df()
        names = dict(con.execute("select skill_id, skill_name from marts.dim_skills").fetchall())
        versions = [v for (v,) in con.execute(
            "select distinct extractor_version from marts.fct_postings where extractor_version is not null order by 1"
        ).fetchall()]
        models = [m for (m,) in con.execute("select distinct model from ml.posting_embeddings order by 1").fetchall()]
    finally:
        con.close()
    vecs = np.vstack(df.pop("embedding").to_list()).astype(np.float32)
    return Build(name, df, vecs, names, ", ".join(versions), ", ".join(models))


def eligible(df: pd.DataFrame) -> np.ndarray:
    """Postings that can stand in for a resume: from a company job board and listing at least MIN_QUERY_SKILLS
    recognised skills."""
    n_skills = df["skills"].apply(lambda s: 0 if s is None else len(s)).to_numpy()
    return ~df["posting_key"].str.startswith("hackernews:").to_numpy() & (n_skills >= MIN_QUERY_SKILLS)


def _score_query(df: pd.DataFrame, vecs: np.ndarray, families: np.ndarray, qvec: np.ndarray,
                 resume_skills: set[str], query_family: str, names: dict[str, str],
                 exclude: np.ndarray | None = None) -> dict[str, dict]:
    sims = vecs @ qvec
    order = np.argsort(-sims, kind="stable")
    if exclude is not None:
        order = order[~exclude[order]]
    order = order[:N_CANDIDATES]
    pool = df.iloc[order].assign(semantic=sims[order], _family=families[order])
    family_of = dict(zip(pool.posting_key, pool._family, strict=True))
    out, ideal = {}, None
    for method in METHODS:
        ranked = rank_candidates(pool, resume_skills, names, top_k=len(pool), method=method)
        if ideal is None:  # one result per company + title either way, so the ideal is method-independent
            ideal = _dcg(sorted((_gain(query_family, family_of[m.posting_key]) for m in ranked), reverse=True)[:K])
        top = ranked[:K]
        gains = [_gain(query_family, family_of[m.posting_key]) for m in top]
        out[method] = {
            "same_family_p": sum(g == 2 for g in gains) / K,
            "ndcg": _dcg(gains) / ideal if ideal else 0.0,
            "thin_share": sum(m.n_listed <= THIN for m in top) / K,
            "mean_matched": sum(m.n_matched for m in top) / K,
            "top3": [f"{m.title} · {m.company_name}" for m in top[:3]],
        }
    return out


def score_queries(build: Build, keys: list[str], qvecs: np.ndarray) -> pd.DataFrame:
    """Rank the build's index for each stand-in resume (a posting in that index). One row per query."""
    df = build.df
    row_of = dict(zip(df["posting_key"], range(len(df)), strict=True))
    families, companies = df["role_family"].to_numpy(), df["company_key"].to_numpy()
    rows = []
    for key, qvec in zip(keys, qvecs, strict=True):
        q = df.iloc[row_of[key]]
        resume = set(q.resume_skills) if q.resume_skills is not None else set()
        r = _score_query(df, build.vecs, families, qvec, resume, q.role_family, build.names,
                         exclude=companies == q.company_key)
        rows.append({"posting_key": key, "role_family": q.role_family, "n_resume_skills": len(resume),
                     **{f"{m}_{k}": r[m][k] for m in METHODS for k in METRICS}})
    return pd.DataFrame(rows)


def summarise(res: pd.DataFrame) -> dict:
    """Each method's metrics with every role family weighing the same, then per family, then per query."""
    cols = [f"{m}_{k}" for m in METHODS for k in METRICS]
    fam = res.groupby("role_family")[cols].mean()
    out: dict = {m: {k: round(float(fam[f"{m}_{k}"].mean()), 4) for k in METRICS} for m in METHODS}
    out["same_family_p_by_family"] = {
        f: {"n": int(n), **{m: round(float(fam.loc[f, f"{m}_same_family_p"]), 3) for m in METHODS}}
        for f, n in res["role_family"].value_counts().sort_index().items()
    }
    out["all_queries"] = {m: {k: round(float(res[f"{m}_{k}"].mean()), 4) for k in METRICS} for m in METHODS}
    return out


def _interval(mean: float, boot: np.ndarray, d: np.ndarray) -> dict:
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"mean": round(float(mean), 4), "ci95": [round(float(lo), 4), round(float(hi), 4)],
            "queries_better": int((d > 0).sum()), "queries_worse": int((d < 0).sum()),
            "queries_tied": int((d == 0).sum())}


def paired_change(diff, groups=None, seed: int = 7, n_boot: int = 2000) -> dict:
    """Mean of paired differences (one per query) with a bootstrap 95% interval.

    With groups (role families) the mean weighs each group the same and the bootstrap resamples within each
    group, so a family's share of the queries can't move the result; per-group figures and the every-query-
    equal mean are added."""
    diff = np.asarray(diff, dtype=float)
    rng = np.random.default_rng(seed)
    if groups is None:
        return _interval(diff.mean(), rng.choice(diff, size=(n_boot, len(diff))).mean(axis=1), diff)
    groups = np.asarray(groups)
    by_group, boots, means = {}, [], []
    for g in sorted(set(groups.tolist())):
        d = diff[groups == g]
        boot = rng.choice(d, size=(n_boot, len(d))).mean(axis=1)
        by_group[g] = _interval(d.mean(), boot, d)
        boots.append(boot)
        means.append(d.mean())
    out = _interval(float(np.mean(means)), np.mean(boots, axis=0), diff)
    out["all_queries"] = _interval(diff.mean(), rng.choice(diff, size=(n_boot, len(diff))).mean(axis=1), diff)
    out["by_family"] = by_group
    return out


def run(seed: int = 7) -> dict:
    build = load_build(config.WAREHOUSE_PATH)
    queries = build.df[eligible(build.df)]
    qvecs = embed([t[:4000] for t in queries["description_text"]], prefix=QUERY_PREFIX)
    res = score_queries(build, queries["posting_key"].tolist(), qvecs)
    standin = summarise(res)
    standin["same_family_p_change"] = paired_change(
        res["dice_same_family_p"] - res["coverage_same_family_p"], res["role_family"], seed)

    families = build.df["role_family"].to_numpy()
    hand = [
        (fam, _score_query(build.df, build.vecs, families, qv, set(extract_skills("", text)), fam, build.names))
        for (fam, text), qv in zip(RESUMES.items(), embed(list(RESUMES.values()), prefix=QUERY_PREFIX), strict=True)
    ]
    hand_summary: dict = {m: {k: round(float(np.mean([r[m][k] for _, r in hand])), 4) for k in METRICS}
                          for m in METHODS}
    hand_summary["same_family_p_change"] = paired_change(
        [r["dice"]["same_family_p"] - r["coverage"]["same_family_p"] for _, r in hand], seed=seed)

    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "k": K, "thin_max_skills": THIN, "n_candidates": N_CANDIDATES, "index_postings": len(build.df),
        "extractor_version": build.extractor_version, "methods": METHOD_NOTES,
        "standin_resumes": {
            "n_queries": len(res),
            "rule": f"every company-board posting in the index with at least {MIN_QUERY_SKILLS} recognised skills",
            "weighting": "each role family weighs the same; all_queries weighs each query the same",
            **standin,
        },
        "handwritten_resumes": {
            "n_queries": len(hand), **hand_summary,
            "per_resume": {fam: {m: {k: r[m][k] for k in ("same_family_p", "thin_share", "top3")} for m in METHODS}
                           for fam, r in hand},
        },
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")

    for name, s, n in ((f"stand-in resumes (n={len(res):,}, each family equal)", report["standin_resumes"], len(res)),
                       (f"hand-written resumes (n={len(hand)})", report["handwritten_resumes"], len(hand))):
        print(f"\n{name}".ljust(44) + "".join(f"{m:>10}" for m in METHODS))
        for k, label in LABELS.items():
            print(f"  {label:<42}" + "".join(f"{s[m][k]:>10.3f}" for m in METHODS))
        c = s["same_family_p_change"]
        print(f"  dice vs coverage precision {c['mean']:+.3f} (95% CI {c['ci95'][0]:+.3f} to {c['ci95'][1]:+.3f}); "
              f"better {c['queries_better']}, worse {c['queries_worse']}, tied {c['queries_tied']} of {n}")
        if "same_family_p_by_family" in s:
            for fam, row in s["same_family_p_by_family"].items():
                print(f"    {fam} ({row['n']})".ljust(44) + "".join(f"{row[m]:>10.3f}" for m in METHODS))
    print(f"\nmatcher eval written to {OUT.relative_to(config.REPO_ROOT)}")
    return report


# ---- two builds, same queries ----------------------------------------------------------------------------------


def shared_queries(base: pd.DataFrame, cur: pd.DataFrame) -> tuple[list[str], dict]:
    """Stand-ins both builds can answer as the same resume: in both indexes with the same text and role family,
    and eligible in either build, so a change that recognises more skills keeps the postings it made eligible."""
    b, c = base.set_index("posting_key"), cur.set_index("posting_key")
    common = b.index.intersection(c.index)
    either = b.index[eligible(base)].union(c.index[eligible(cur)]).intersection(common)
    same_text = b.loc[either, "description_text"].to_numpy() == c.loc[either, "description_text"].to_numpy()
    same_family = b.loc[either, "role_family"].to_numpy() == c.loc[either, "role_family"].to_numpy()
    info = {
        "postings_in_both": len(common),
        "only_in_baseline": len(b.index.difference(c.index)),
        "only_in_current": len(c.index.difference(b.index)),
        "eligible_in_either": len(either),
        "dropped_text_changed": int((~same_text).sum()),
        "dropped_family_changed": int((same_text & ~same_family).sum()),
    }
    return sorted(either[same_text & same_family]), info


def compare_builds(base: Build, cur: Build, embed_queries: Callable[[list[str]], np.ndarray],
                   seed: int = 7) -> dict:
    """Score both builds on the same stand-in resumes and pair the results query by query."""
    if base.model != cur.model:
        raise ValueError(f"the builds use different embedding models ({base.model} vs {cur.model}); "
                         "the queries would have to be embedded once per model, which isn't supported")
    keys, pool = shared_queries(base.df, cur.df)
    if not keys:
        raise ValueError("the two builds share no stand-in resumes")
    texts = cur.df.set_index("posting_key").loc[keys, "description_text"]
    qvecs = embed_queries([t[:4000] for t in texts])
    rb, rc = score_queries(base, keys, qvecs), score_queries(cur, keys, qvecs)
    families = rc["role_family"].to_numpy()
    return {
        "pool": pool,
        "queries": {"n": len(keys), "by_family": {k: int(v) for k, v in
                                                  rc["role_family"].value_counts().sort_index().items()}},
        "baseline_metrics": summarise(rb),
        "current_metrics": summarise(rc),
        "same_family_p_change": {
            m: paired_change(rc[f"{m}_same_family_p"] - rb[f"{m}_same_family_p"], families, seed) for m in METHODS
        },
    }


def compare(baseline_path: Path, seed: int = 7) -> dict:
    base, cur = load_build(baseline_path, "baseline"), load_build(config.WAREHOUSE_PATH, "current")
    result = compare_builds(base, cur, lambda texts: embed(texts, prefix=QUERY_PREFIX), seed)
    builds = {b.name: {"warehouse": p.name, "extractor_version": b.extractor_version, "skills_in_taxonomy":
                       len(b.names), "index_postings": len(b.df), "model": b.model}
              for b, p in ((base, baseline_path), (cur, config.WAREHOUSE_PATH))}
    report = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "k": K, "n_candidates": N_CANDIDATES,
        "scoring": "the current code for both builds; each brings its own postings, skills, vectors and "
                   "resume-side skills",
        "query_rule": f"company-board postings with at least {MIN_QUERY_SKILLS} recognised skills in either build, "
                      "in both indexes with the same text and role family",
        "builds": builds, "methods": METHOD_NOTES, **result,
    }
    COMPARE_OUT.parent.mkdir(parents=True, exist_ok=True)
    COMPARE_OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    _print_comparison(report)
    return report


def _print_comparison(r: dict) -> None:
    print("\nsame queries, two builds, both ranked by the current scoring code")
    for name, b in r["builds"].items():
        print(f"  {name:<9} {b['warehouse']} · extractor {b['extractor_version']} · {b['skills_in_taxonomy']} "
              f"skills · {b['index_postings']:,} postings")
    p = r["pool"]
    print(f"  candidate pool: {p['postings_in_both']:,} postings in both, {p['only_in_baseline']:,} only in the "
          f"baseline, {p['only_in_current']:,} only in the current build")
    print(f"  queries: {r['queries']['n']:,} stand-in resumes (left out: {p['dropped_text_changed']} with changed "
          f"text, {p['dropped_family_changed']} with a changed role family)")
    base_p, cur_p = r["baseline_metrics"]["same_family_p_by_family"], r["current_metrics"]["same_family_p_by_family"]
    d = r["same_family_p_change"]["dice"]
    print("\nsame-family precision@10 with dice (the app's ranking)")
    print(f"  {'role family':<24}{'n':>6}{'baseline':>10}{'current':>9}{'change':>9}   {'95% CI':<17}{'better':>7}"
          f"{'worse':>7}")

    def line(label: str, n: int, before: float, after: float, c: dict) -> None:
        print(f"  {label:<24}{n:>6,}{before:>10.3f}{after:>9.3f}{c['mean']:>+9.3f}   "
              f"{c['ci95'][0]:+.3f} to {c['ci95'][1]:+.3f}{c['queries_better']:>7}{c['queries_worse']:>7}")

    for fam, c in d["by_family"].items():
        line(fam, base_p[fam]["n"], base_p[fam]["dice"], cur_p[fam]["dice"], c)
    n = r["queries"]["n"]
    line("each family equal", n, r["baseline_metrics"]["dice"]["same_family_p"],
         r["current_metrics"]["dice"]["same_family_p"], d)
    line("each query equal", n, r["baseline_metrics"]["all_queries"]["dice"]["same_family_p"],
         r["current_metrics"]["all_queries"]["dice"]["same_family_p"], d["all_queries"])
    others = "; ".join(f"{m} {r['same_family_p_change'][m]['mean']:+.3f} (95% CI "
                       f"{r['same_family_p_change'][m]['ci95'][0]:+.3f} to {r['same_family_p_change'][m]['ci95'][1]:+.3f})"
                       for m in METHODS if m != "dice")
    print(f"\nother methods, each family equal: {others}")
    bm, cm = r["baseline_metrics"]["dice"], r["current_metrics"]["dice"]
    print(f"dice, each family equal: thin results in top 10 {bm['thin_share']:.3f} -> {cm['thin_share']:.3f}; "
          f"skills shared per result {bm['mean_matched']:.2f} -> {cm['mean_matched']:.2f}")
    print(f"comparison written to {COMPARE_OUT.relative_to(config.REPO_ROOT)}")


def save_baseline(dest: Path | None = None) -> Path:
    """Copy the warehouse aside before changing the extractor, the embedded text or the title rules; rebuild,
    then compare with `hiresignal evaluate-matcher --baseline`."""
    src, dest = config.WAREHOUSE_PATH, dest or config.BASELINE_WAREHOUSE_PATH
    if src.with_name(src.name + ".wal").exists():
        raise ValueError(f"{src.name} has a write-ahead log, so a build is running or was interrupted; "
                         "let it finish (or run it again) before saving a baseline")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    con = duckdb.connect(str(dest), read_only=True)
    try:
        versions = ", ".join(v for (v,) in con.execute(
            "select distinct extractor_version from marts.fct_postings where extractor_version is not null order by 1"
        ).fetchall())
    finally:
        con.close()
    shown = dest.relative_to(config.REPO_ROOT) if dest.is_relative_to(config.REPO_ROOT) else dest
    print(f"snapshot: saved {shown} (extractor {versions}). After the change and a rebuild, compare with\n"
          f"  hiresignal evaluate-matcher --baseline {shown}")
    return dest
