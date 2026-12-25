import re
from pathlib import Path

import huggingface_hub
import pytest

from hiresignal import builds, config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def hub(monkeypatch):
    """A stand-in Hub whose latest commit and availability the test controls."""
    state = {"sha": "aaa", "up": True, "downloads": 0}

    class Api:
        def dataset_info(self, *a, **k):
            if not state["up"]:
                raise ConnectionError("hub is down")
            return type("Info", (), {"sha": state["sha"]})()

    def download(repo, revision, local_dir, **k):
        state["downloads"] += 1
        w = Path(local_dir) / builds.WAREHOUSE_FILE
        w.parent.mkdir(parents=True)
        w.write_text(revision)

    monkeypatch.setattr(huggingface_hub, "HfApi", Api)
    monkeypatch.setattr(huggingface_hub, "snapshot_download", download)
    return state


def test_app_moves_to_each_new_build_and_keeps_only_the_previous_one(hub, tmp_path):
    assert builds.latest_published(tmp_path).warehouse.read_text() == "aaa"
    builds.latest_published(tmp_path)
    assert hub["downloads"] == 1  # nothing new, nothing downloaded
    for sha in ("bbb", "ccc"):
        hub["sha"] = sha
        assert builds.latest_published(tmp_path).revision == sha
    assert {p.name for p in tmp_path.iterdir()} == {"bbb", "ccc"}


def test_app_keeps_serving_the_last_build_when_the_hub_is_down(hub, tmp_path):
    hub["up"] = False
    with pytest.raises(ConnectionError):
        builds.latest_published(tmp_path)
    hub["up"] = True
    builds.latest_published(tmp_path)
    hub["up"] = False
    assert builds.latest_published(tmp_path).revision == "aaa"


def test_a_local_build_wins(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "WAREHOUSE_PATH", tmp_path / "w.duckdb")
    assert builds.local_build() is None
    (tmp_path / "w.duckdb").write_bytes(b"x")
    assert not builds.current().published


def test_app_requirements_match_the_lock_file():
    """The salary model is a pickle: a different scikit-learn in the hosted app could fail or predict differently."""
    lock = dict(re.findall(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"', (ROOT / "uv.lock").read_text()))
    pins = re.findall(r"^([\w-]+)==(\S+)$", (ROOT / "app" / "requirements.txt").read_text(), re.M)
    assert len(pins) > 10
    assert {n: v for n, v in pins if lock[n.replace("_", "-").lower()] != v} == {}
