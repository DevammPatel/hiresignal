"""Which build the app reads: the one on this machine, or the latest one the daily pipeline published.

Published builds are downloaded by commit, each into its own folder, so the warehouse, the model and the eval
results always belong together and a half-finished download is never opened.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from hiresignal import config
from hiresignal.publish import MODEL_FILE, RUN_RESULTS_FILE, WAREHOUSE_FILE

DONE = ".complete"


@dataclass(frozen=True)
class Build:
    revision: str  # changes whenever the data does, so it can key caches
    warehouse: Path
    model: Path
    run_results: Path
    evals: Path  # folder with ml_summary.json, salary_parser.json, ...
    published: bool


def local_build() -> Build | None:
    w = config.WAREHOUSE_PATH
    if not w.exists():
        return None
    return Build(f"local-{w.stat().st_mtime_ns}", w, config.ARTIFACTS_DIR / "salary_model.joblib",
                 config.DBT_DIR / "target" / "run_results.json", config.REPORTS_DIR / "evals", published=False)


def _published(folder: Path) -> Build:
    return Build(folder.name, folder / WAREHOUSE_FILE, folder / MODEL_FILE, folder / RUN_RESULTS_FILE,
                 folder / "meta", published=True)


def latest_published(root: Path | None = None) -> Build:
    """Download the newest published build if we don't have it yet. If the Hub can't be reached, keep the last one."""
    from huggingface_hub import HfApi, snapshot_download

    root = root or config.DATA_DIR / "published"
    have = sorted((p.parent for p in root.glob(f"*/{DONE}")), key=lambda p: (p / DONE).stat().st_mtime, reverse=True)
    try:
        sha = HfApi().dataset_info(config.HF_READ_REPO, token=False).sha
        folder = root / sha
        if folder not in have:
            snapshot_download(config.HF_READ_REPO, repo_type="dataset", revision=sha, local_dir=str(folder), token=False,
                              allow_patterns=[WAREHOUSE_FILE, MODEL_FILE, "meta/*"])
            (folder / DONE).touch()
            for old in have[1:]:  # the previous build stays: open sessions may still be reading it
                shutil.rmtree(old, ignore_errors=True)
        return _published(folder)
    except Exception:
        if have:
            return _published(have[0])
        raise


def current() -> Build:
    return local_build() or latest_published()
