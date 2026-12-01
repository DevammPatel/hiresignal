"""The matcher eval's queries, scoring and build comparison, on tiny synthetic builds (no embedding model)."""

import duckdb
import numpy as np
import pandas as pd
import pytest

from hiresignal import config
from hiresignal.evals import matcher as ev

SIX = ["python", "sql", "spark", "airflow", "dbt", "kafka"]
ANALYST = ["tableau", "sql", "excel"]
ML = ["pytorch", "python", "docker"]


def _vec(*weights: float) -> np.ndarray:
    v = np.array(weights, dtype=np.float32)
    return v / np.linalg.norm(v)


def _build(rows, name="current") -> ev.Build:
    """rows: (posting_key, company, role_family, skills, resume_skills, text, vector)."""
    rows = sorted(rows, key=lambda r: r[0])
    df = pd.DataFrame([
        {"posting_key": key, "title": f"{family} role", "company_name": company, "company_key": company.lower(),
         "role_family": family, "location": None, "url": None, "skills": skills, "resume_skills": resume,
         "salary_min_usd": None, "salary_max_usd": None, "description_text": text}
        for key, company, family, skills, resume, text, _ in rows
    ])
    return ev.Build(name, df, np.vstack([r[6] for r in rows]), {}, "test", "test-model")


def _postings(rows: dict) -> pd.DataFrame:
    return pd.DataFrame([{"posting_key": k, "skills": s, "description_text": t, "role_family": f}
                         for k, (s, t, f) in rows.items()])


# A query from Query Co and two candidates equally close in meaning: one analyst role, one ML role.
def _two_candidates(query_resume_skills):
    return [
        ("greenhouse:q", "Query Co", "data_analysis", SIX, query_resume_skills, "query text", _vec(1, 0, 0)),
        ("greenhouse:a", "Alpha", "data_analysis", ANALYST, [], "a", _vec(1, 1, 0)),
        ("greenhouse:b", "Beta", "ml_engineering", ML, [], "b", _vec(1, 0, 1)),
    ]


def test_stand_ins_come_from_company_boards_with_enough_skills():
    df = pd.DataFrame({"posting_key": ["greenhouse:a", "lever:b", "hackernews:c", "ashby:d"],
                       "skills": [SIX, SIX[:5], SIX, None]})
    assert ev.eligible(df).tolist() == [True, False, False, False]


def test_each_build_answers_with_its_own_resume_side_skills():
    q = np.array([_vec(1, 0, 0)])
    analyst = ev.score_queries(_build(_two_candidates(ANALYST)), ["greenhouse:q"], q)
    ml = ev.score_queries(_build(_two_candidates(ML)), ["greenhouse:q"], q)
    assert analyst.dice_ndcg[0] == pytest.approx(1.0)  # the analyst role first
    assert ml.dice_ndcg[0] == pytest.approx(2 / np.log2(3) / 2)  # the ML role first, the analyst role second
    assert analyst.semantic_ndcg[0] == ml.semantic_ndcg[0]  # meaning alone can't tell the two builds apart
    assert analyst.n_resume_skills[0] == 3


def test_the_query_never_finds_its_own_company():
    rows = _two_candidates(ANALYST) + [("greenhouse:q2", "Query Co", "data_analysis", ANALYST, [], "q2",
                                        _vec(1, 0, 0))]
    res = ev.score_queries(_build(rows), ["greenhouse:q"], np.array([_vec(1, 0, 0)]))
    assert res.dice_same_family_p[0] == pytest.approx(1 / ev.K)  # Alpha only; the sibling posting is held out


def test_paired_change_weighs_each_family_the_same():
    diff = np.array([0.1, 0.1, 0.1, 0.1, 0.0])
    out = ev.paired_change(diff, np.array(["a", "a", "a", "a", "b"]))
    assert out["mean"] == pytest.approx(0.05)  # (0.1 + 0.0) / 2: four queries in one family don't count 4x
    assert out["all_queries"]["mean"] == pytest.approx(0.08)
    assert out["by_family"]["a"]["ci95"] == pytest.approx([0.1, 0.1])
    assert (out["queries_better"], out["queries_worse"], out["queries_tied"]) == (4, 0, 1)


def test_paired_change_interval_is_reproducible_and_brackets_the_mean():
    diff = np.random.default_rng(0).choice([-0.1, 0.0, 0.1, 0.2], size=200)
    families = np.repeat(["a", "b", "c", "d"], 50)
    first, again = ev.paired_change(diff, families), ev.paired_change(diff, families)
    assert first == again
    assert first["ci95"][0] < first["mean"] < first["ci95"][1]
    assert set(ev.paired_change(diff)) == {"mean", "ci95", "queries_better", "queries_worse", "queries_tied"}


def test_shared_queries_keep_postings_either_build_made_eligible():
    base = _postings({"greenhouse:1": (SIX[:5], "text 1", "data_analysis"),  # 5 skills: not a query here...
                      "greenhouse:2": (SIX, "text 2", "data_engineering"),
                      "greenhouse:3": (SIX, "old text", "data_engineering"),
                      "greenhouse:4": (SIX, "text 4", "data_science"),
                      "greenhouse:5": (SIX, "text 5", "data_science")})
    cur = _postings({"greenhouse:1": (SIX, "text 1", "data_analysis"),  # ...but a new skill made it one
                     "greenhouse:2": (SIX, "text 2", "data_engineering"),
                     "greenhouse:3": (SIX, "new text", "data_engineering"),  # edited: not the same resume any more
                     "greenhouse:4": (SIX, "text 4", "ml_engineering"),  # relabelled: a different yardstick
                     "greenhouse:6": (SIX, "text 6", "data_science")})
    keys, info = ev.shared_queries(base, cur)
    assert keys == ["greenhouse:1", "greenhouse:2"]
    assert info == {"postings_in_both": 4, "only_in_baseline": 1, "only_in_current": 1, "eligible_in_either": 4,
                    "dropped_text_changed": 1, "dropped_family_changed": 1}


def test_a_build_compared_with_itself_shows_no_change():
    build = _build(_two_candidates(ANALYST))
    out = ev.compare_builds(build, build, lambda texts: np.array([_vec(1, 0, 0)] * len(texts)))
    for method in ev.METHODS:
        change = out["same_family_p_change"][method]
        assert (change["mean"], change["ci95"]) == (0.0, [0.0, 0.0])
        assert change["queries_tied"] == out["queries"]["n"] == 1


def test_builds_with_different_embedding_models_are_not_compared():
    a, b = _build(_two_candidates(ANALYST)), _build(_two_candidates(ANALYST))
    b.model = "another-model"
    with pytest.raises(ValueError, match="embedding models"):
        ev.compare_builds(a, b, lambda texts: np.zeros((len(texts), 3)))


def _warehouse(path, resume_skills=True):
    con = duckdb.connect(str(path))
    con.execute("create schema marts; create schema ml")
    con.execute("""create table marts.fct_postings as select * from (values
        ('greenhouse:1', 'Data Analyst', 'Acme', 'acme', 'data_analysis', 'Berlin', null, 'https://x/1',
         ['sql', 'excel'], null::double, null::double, true, false, '2026.11.28-1'),
        ('lever:2', 'Data Engineer', 'Beta', 'beta', 'data_engineering', null, 'Remote', 'https://x/2',
         ['sql'], 90000, 120000, true, false, '2026.11.28-1'))
        t(posting_key, title, company_name, company_key, role_family, metro, location_raw, url, skills,
          salary_min_usd, salary_max_usd, is_open, is_duplicate, extractor_version)""")
    con.execute("""create table marts.dim_posting_text as select * from (values
        ('greenhouse:1', 'SQL and Excel'), ('lever:2', 'SQL')) t(posting_key, description_text)""")
    con.execute("""create table marts.dim_skills as select * from (values
        ('sql', 'SQL'), ('excel', 'Excel')) t(skill_id, skill_name)""")
    extra = ", ['sql', 'excel']::VARCHAR[] as resume_skills" if resume_skills else ""
    con.execute(f"""create table ml.posting_embeddings as select posting_key, [1, 0, 0]::FLOAT[3] as embedding,
        'test-model' as model{extra} from marts.fct_postings""")
    con.close()


def test_load_build_reads_the_index_with_its_taxonomy(tmp_path):
    _warehouse(tmp_path / "wh.duckdb")
    build = ev.load_build(tmp_path / "wh.duckdb")
    assert build.df.posting_key.tolist() == ["greenhouse:1", "lever:2"]
    assert build.vecs.shape == (2, 3)
    assert (build.extractor_version, build.model, len(build.names)) == ("2026.11.28-1", "test-model", 2)
    assert list(build.df.resume_skills[0]) == ["sql", "excel"]


def test_a_warehouse_without_resume_side_skills_is_refused(tmp_path):
    _warehouse(tmp_path / "old.duckdb", resume_skills=False)
    with pytest.raises(ValueError, match="no resume-side skills"):
        ev.load_build(tmp_path / "old.duckdb")


def test_snapshot_copies_the_warehouse_but_not_during_a_write(tmp_path, monkeypatch):
    _warehouse(tmp_path / "hiresignal.duckdb")
    monkeypatch.setattr(config, "WAREHOUSE_PATH", tmp_path / "hiresignal.duckdb")
    saved = ev.save_baseline(tmp_path / "baseline.duckdb")
    assert ev.load_build(saved).extractor_version == "2026.11.28-1"
    (tmp_path / "hiresignal.duckdb.wal").write_bytes(b"")
    with pytest.raises(ValueError, match="write-ahead log"):
        ev.save_baseline(tmp_path / "again.duckdb")
