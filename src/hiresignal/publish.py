"""Persist the lake between stateless CI runs and publish the open dataset, using a Hugging Face
*dataset* repo: free, public, versioned (every push is a commit), and readable straight from DuckDB
(`read_parquet('hf://datasets/<repo>/lake/raw/observations/**/*.parquet')`).

    pull:    HF -> data/   (start of the daily GitHub Actions run; public, so it needs no token)
    publish: data/ -> HF   (end of the run: lake + warehouse + model + eval results)

Publishing needs HF_DATASET_REPO (e.g. "your-name/hiresignal") and HF_TOKEN with write access.
"""

from __future__ import annotations

from pathlib import Path

from tenacity import retry, stop_after_attempt, wait_exponential

from hiresignal import config

WAREHOUSE_FILE = "warehouse/hiresignal.duckdb"
MODEL_FILE = "artifacts/salary_model.joblib"
RUN_RESULTS_FILE = "meta/dbt_run_results.json"
EVAL_FILES = ("ml_summary.json", "salary_parser.json", "matcher.json")


def configured() -> bool:
    return bool(config.HF_DATASET_REPO and config.HF_TOKEN)


def pull() -> None:
    from huggingface_hub import HfApi, snapshot_download

    if configured():  # first run ever: the repo has to exist before it can be read
        HfApi(token=config.HF_TOKEN).create_repo(config.HF_DATASET_REPO, repo_type="dataset", exist_ok=True)
    snapshot_download(config.HF_READ_REPO, repo_type="dataset", local_dir=str(config.DATA_DIR),
                      allow_patterns=["lake/raw/**", "lake/silver/**"], token=config.HF_TOKEN or False)
    print(f"pulled lake from hf://datasets/{config.HF_READ_REPO}")


def files_to_publish(remote: set[str]) -> dict[str, Path]:
    """Path in the dataset -> local file. Lake files never change once written, so only new ones are sent."""
    lake = {f"lake/{p.relative_to(config.LAKE_DIR).as_posix()}": p for p in sorted(config.LAKE_DIR.rglob("*.parquet"))}
    out = {k: p for k, p in lake.items() if k not in remote}
    build = {
        WAREHOUSE_FILE: config.WAREHOUSE_PATH,
        MODEL_FILE: config.ARTIFACTS_DIR / "salary_model.joblib",
        RUN_RESULTS_FILE: config.DBT_DIR / "target" / "run_results.json",
        "README.md": config.REPO_ROOT / "docs" / "dataset_card.md",
        **{f"meta/{name}": config.REPORTS_DIR / "evals" / name for name in EVAL_FILES},
    }
    return out | {k: p for k, p in build.items() if p.exists()}


@retry(stop=stop_after_attempt(4), wait=wait_exponential(multiplier=15, max=120), reraise=True)
def _commit(api) -> tuple[str, int]:
    """One commit for everything, so readers never see a new warehouse next to yesterday's model.

    The Hub sometimes rejects a commit because a large file it just received isn't visible yet (this killed the
    2026-12-06 run). The operations are rebuilt on every attempt, because a used one skips its upload.
    """
    from huggingface_hub import CommitOperationAdd

    remote = set(api.list_repo_files(config.HF_DATASET_REPO, repo_type="dataset"))
    files = files_to_publish(remote)
    ops = [CommitOperationAdd(path_in_repo=k, path_or_fileobj=str(p)) for k, p in files.items()]
    info = api.create_commit(config.HF_DATASET_REPO, operations=ops, repo_type="dataset", commit_message="daily build")
    return info.oid, len(ops)


def publish() -> None:
    if not configured():
        print("HF lake not configured (HF_DATASET_REPO/HF_TOKEN): nothing published.")
        return
    from huggingface_hub import HfApi

    if not config.WAREHOUSE_PATH.exists():
        raise SystemExit("no warehouse to publish: run `hiresignal build` first")
    sha, n = _commit(HfApi(token=config.HF_TOKEN))
    print(f"published {n} files to https://huggingface.co/datasets/{config.HF_DATASET_REPO} ({sha[:8]})")
