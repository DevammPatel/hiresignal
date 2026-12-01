"""`hiresignal` command line: every pipeline stage is one command, `run` chains them all.

    hiresignal run            # extract -> fx -> enrich -> dbt build -> ml -> evals -> report
    hiresignal extract        # fetch all boards into the bronze lake
    hiresignal build          # dbt seed + build (models + tests + unit tests)
    hiresignal app            # launch the Streamlit app
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer

from hiresignal import config

app = typer.Typer(add_completion=False, no_args_is_help=True, help="HireSignal data platform CLI")


def _dbt_env() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        HIRESIGNAL_LAKE_DIR=str(config.LAKE_DIR),
        HIRESIGNAL_WAREHOUSE=str(config.WAREHOUSE_PATH),
        DBT_PROFILES_DIR=str(config.DBT_DIR),
    )
    return env


def _dbt(*args: str) -> None:
    config.WAREHOUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    dbt = os.path.join(os.path.dirname(sys.executable), "dbt")
    cmd = [dbt, *args, "--project-dir", str(config.DBT_DIR)]
    typer.echo(f"$ dbt {' '.join(args)}")
    res = subprocess.run(cmd, env=_dbt_env(), cwd=config.DBT_DIR)
    if res.returncode != 0:
        raise typer.Exit(res.returncode)


@app.command()
def extract(
    only: Annotated[list[str] | None, typer.Option(help="Restrict to sources: greenhouse, lever, ashby, hackernews")] = None,
    limit: Annotated[int | None, typer.Option(help="Only the first N boards (smoke tests)")] = None,
) -> None:
    """Fetch every enabled board (+ HN) into the bronze lake."""
    from hiresignal.extract import run_extract

    run_extract(set(only) if only else None, limit)


@app.command()
def fx() -> None:
    """Load ECB reference FX rates (for USD salary normalisation)."""
    from hiresignal.extract import run_fx

    run_fx()


@app.command()
def enrich(full: bool = typer.Option(False, help="Re-enrich everything, not just new versions")) -> None:
    """Normalise raw payloads + extract skills, salary, seniority, location (silver layer)."""
    from hiresignal.enrich.pipeline import run_enrich

    run_enrich(full=full)


@app.command()
def build(select: Annotated[str | None, typer.Option(help="dbt selector")] = None) -> None:
    """dbt seed + build: models, data tests, unit tests and contracts."""
    _dbt("seed", "--quiet")
    _dbt("build", "--exclude", "resource_type:seed", *(["--select", select] if select else []))


@app.command()
def freshness() -> None:
    """dbt source freshness check on the lake."""
    _dbt("source", "freshness")


@app.command()
def docs() -> None:
    """Generate the dbt docs site (lineage graph + column docs) into transform/target."""
    _dbt("docs", "generate")


@app.command()
def train() -> None:
    """Train the salary model + skill clusters + survival curves (writes ml_* tables)."""
    from hiresignal.ml.run import run_all

    run_all()


@app.command()
def evaluate() -> None:
    """Evaluate the rule-based extractors against ATS ground truth."""
    from hiresignal.evals.salary_parser import run as run_salary_eval

    run_salary_eval()


@app.command("label-sample")
def label_sample(per_family: int = typer.Option(15, help="Titles per predicted family")) -> None:
    """Write a stratified sample of titles to label (gold set for the role-family classifier)."""
    from hiresignal.evals.title_classifier import sample

    sample(per_family)


@app.command("score-titles")
def score_titles() -> None:
    """Score the role-family rules against your hand labels (per-family P/R/F1 + confusions)."""
    from hiresignal.evals.title_classifier import score

    score()


@app.command()
def embed() -> None:
    """Embed open postings for semantic search / resume matching (local ONNX model, free)."""
    from hiresignal.matching.matcher import build_index

    build_index()


@app.command("evaluate-matcher")
def evaluate_matcher(
    baseline: Annotated[Path | None, typer.Option(
        help="A warehouse saved with `hiresignal snapshot`: rank the same queries with it and the current build")] = None,
) -> None:
    """Score the resume matcher's ranking (same-family precision, nDCG, thin results): old vs current scoring,
    or with --baseline, an earlier build vs the current one on the same queries."""
    from hiresignal.evals import matcher as ev

    try:
        ev.compare(baseline) if baseline else ev.run()
    except ValueError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e


@app.command()
def snapshot(
    to: Annotated[Path | None, typer.Option(help="Where to save it (default: data/warehouse/baseline.duckdb)")] = None,
) -> None:
    """Save a copy of the warehouse before a change, to compare the next build with (evaluate-matcher --baseline)."""
    from hiresignal.evals.matcher import save_baseline

    try:
        save_baseline(to)
    except ValueError as e:
        typer.secho(str(e), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from e


@app.command()
def report() -> None:
    """Write the weekly market report (Markdown + charts) into reports/."""
    from hiresignal.report import write_report

    write_report()


@app.command("llm-extract")
def llm_extract(limit: int = typer.Option(50, help="Postings to process (free tiers are rate limited)")) -> None:
    """Optional: structured LLM extraction on a sample (needs LLM_* env vars)."""
    from hiresignal.llm.extract import run_llm_extraction

    run_llm_extraction(limit=limit)


@app.command()
def pull() -> None:
    """Download the lake from the Hugging Face dataset repo (CI start)."""
    from hiresignal.publish import pull as _pull

    _pull()


@app.command()
def publish() -> None:
    """Upload lake + warehouse + model to the Hugging Face dataset repo (CI end)."""
    from hiresignal.publish import publish as _publish

    _publish()


@app.command("app")
def run_app(port: int = 8501) -> None:
    """Launch the Streamlit app."""
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(config.REPO_ROOT / "app" / "streamlit_app.py"),
                    "--server.port", str(port)], check=False)


@app.command()
def run(skip_extract: bool = typer.Option(False, help="Reuse the lake as-is (no API calls)")) -> None:
    """The whole daily pipeline, in order. This is what GitHub Actions runs on a cron."""
    if not skip_extract:
        fx()
        extract(None, None)
    enrich(False)
    build(None)
    train()
    evaluate()
    embed()
    evaluate_matcher(None)
    report()
    typer.secho("pipeline complete", fg=typer.colors.GREEN)


if __name__ == "__main__":
    app()
