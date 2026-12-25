import pytest
from tenacity import wait_none

from hiresignal import config, publish


@pytest.fixture
def build(tmp_path, monkeypatch):
    for name, sub in (("LAKE_DIR", "lake"), ("ARTIFACTS_DIR", "artifacts"), ("DBT_DIR", "dbt"), ("REPORTS_DIR", "reports")):
        monkeypatch.setattr(config, name, tmp_path / sub)
    monkeypatch.setattr(config, "WAREHOUSE_PATH", tmp_path / "w.duckdb")
    monkeypatch.setattr(config, "HF_DATASET_REPO", "someone/hiresignal")
    monkeypatch.setattr(config, "HF_TOKEN", "test-token")
    for f in ("lake/raw/observations/dt=1/a.parquet", "lake/raw/observations/dt=2/b.parquet", "w.duckdb",
              "artifacts/salary_model.joblib"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_bytes(b"x")


def test_only_new_lake_files_are_sent_with_the_build(build):
    files = publish.files_to_publish({"lake/raw/observations/dt=1/a.parquet", publish.WAREHOUSE_FILE})
    assert "lake/raw/observations/dt=1/a.parquet" not in files
    assert {"lake/raw/observations/dt=2/b.parquet", publish.WAREHOUSE_FILE, publish.MODEL_FILE} <= set(files)


def test_a_rejected_commit_is_retried_with_fresh_operations(build, monkeypatch):
    seen = []

    class Api:
        def list_repo_files(self, *a, **k):
            return []

        def create_commit(self, *a, operations, **k):
            seen.append(operations)
            if len(seen) < 3:
                raise RuntimeError("an LFS pointer pointed to a file that does not exist")
            return type("Info", (), {"oid": "abc"})()

    monkeypatch.setattr(publish._commit.retry, "wait", wait_none())
    oid, n = publish._commit(Api())
    assert oid == "abc" and len(seen) == 3 and n == len(seen[0])
    assert seen[0][0] is not seen[1][0]
