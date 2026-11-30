"""Persist the lake between stateless CI runs and publish the open dataset, using a Hugging Face
*dataset* repo: free, public, versioned (every push is a commit), and readable straight from DuckDB
(`read_parquet('hf://datasets/<repo>/lake/raw/observations/**/*.parquet')`).

    pull:    HF -> data/   (start of the daily GitHub Actions run)
    publish: data/ -> HF   (end of the run: lake + warehouse + model)

Needs HF_DATASET_REPO (e.g. "your-name/hiresignal") and HF_TOKEN with write access.
"""

from __future__ import annotations

from hiresignal import config


def configured() -> bool:
    return bool(config.HF_DATASET_REPO and config.HF_TOKEN)


def _api():
    from huggingface_hub import HfApi

    api = HfApi(token=config.HF_TOKEN)
    api.create_repo(config.HF_DATASET_REPO, repo_type="dataset", exist_ok=True)
    return api


def pull() -> None:
    from huggingface_hub import snapshot_download

    if not configured():
        print("HF lake not configured (HF_DATASET_REPO/HF_TOKEN): starting from the local lake.")
        return
    _api()
    snapshot_download(config.HF_DATASET_REPO, repo_type="dataset", local_dir=str(config.DATA_DIR),
                      allow_patterns=["lake/raw/**", "lake/silver/**"], token=config.HF_TOKEN)
    print(f"pulled lake from hf://datasets/{config.HF_DATASET_REPO}")


def publish() -> None:
    if not configured():
        print("HF lake not configured (HF_DATASET_REPO/HF_TOKEN): nothing published.")
        return
    api = _api()
    api.upload_folder(repo_id=config.HF_DATASET_REPO, repo_type="dataset", folder_path=str(config.LAKE_DIR),
                      path_in_repo="lake", commit_message="daily lake update")
    api.upload_file(repo_id=config.HF_DATASET_REPO, repo_type="dataset",
                    path_or_fileobj=str(config.WAREHOUSE_PATH), path_in_repo="warehouse/hiresignal.duckdb",
                    commit_message="daily warehouse build")
    model = config.ARTIFACTS_DIR / "salary_model.joblib"
    if model.exists():
        api.upload_file(repo_id=config.HF_DATASET_REPO, repo_type="dataset", path_or_fileobj=str(model),
                        path_in_repo="artifacts/salary_model.joblib", commit_message="daily model")
    print(f"published to https://huggingface.co/datasets/{config.HF_DATASET_REPO}")
