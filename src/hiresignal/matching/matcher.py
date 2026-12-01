"""Resume -> job matching: hybrid of semantic similarity and an explainable skill fit.

  * Embeddings: BAAI/bge-small-en-v1.5 via fastembed (ONNX, CPU, free, ~70MB, no API key).
  * Vector store: the warehouse itself. Embeddings live in a DuckDB FLOAT[384] column and are
    searched with array_cosine_similarity - for ~2k-30k vectors a separate vector DB is overkill.
  * Score = 0.8 * semantic + 0.2 * skill fit, so every match can be *explained*
    ("you have 6 of the 15 skills it lists, and it uses 6 of your 7").
  * Skill fit = Dice overlap 2|M| / (|R| + |P|) of resume skills R and posting skills P, M = R & P.
    It is the F1 of two shares: the posting's listed skills you have (coverage) and your skills the
    posting uses. The first version scored coverage alone at weight 0.35, so any posting listing one or
    two of your skills got a perfect skill score: in the offline eval 37% of top-10 results were such
    thin postings. 0.2 is the smallest weight that reaches the eval's precision plateau; heavier weights
    pull tool-heavy postings from neighbouring roles into the results. `hiresignal evaluate-matcher`
    compares the versions (reports/evals/matcher.json).
"""

from __future__ import annotations

import multiprocessing
import os
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import lru_cache

import duckdb
import numpy as np
import pandas as pd

from hiresignal import config
from hiresignal.enrich.boilerplate import strip_lines
from hiresignal.enrich.skills import extract_skills

MODEL_NAME = "BAAI/bge-small-en-v1.5"
DIM = 384
W_SEMANTIC, W_SKILLS = 0.8, 0.2
FIRST_VERSION_WEIGHTS = (0.65, 0.35)  # semantic, coverage: kept only for the offline comparison
METHODS = ("dice", "coverage", "semantic")  # current, first version, meaning-only baseline
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
N_CANDIDATES = 200  # nearest postings by meaning that the hybrid score re-ranks


@lru_cache(maxsize=1)
def _embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=MODEL_NAME, cache_dir=str(config.DATA_DIR / "models"))


def embed(texts: list[str], prefix: str = "") -> np.ndarray:
    vecs = np.array(list(_embedder().embed([prefix + t for t in texts], batch_size=32)), dtype=np.float32)
    return vecs / np.linalg.norm(vecs, axis=1, keepdims=True)


def _doc(title: str, skills: list[str], text: str) -> str:
    # Title + skills first: they carry most signal; the description is truncated to keep it fast.
    return f"{title}. Skills: {', '.join(skills or [])}. {text[:1500]}"


def _resume_skills(text: str) -> list[str]:
    return extract_skills("", text)


def resume_side_skills(texts: list[str], workers: int | None = None) -> list[list[str]]:
    """What the resume path recognises in each text (no title, no vendor rule), in parallel (~15 ms a text).
    Spawned workers: the caller holds a DuckDB connection, and forking a threaded process is unsafe."""
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(workers, mp_context=multiprocessing.get_context("spawn")) as pool:
        return list(pool.map(_resume_skills, texts, chunksize=32))


def build_index(only_data_ai: bool = True) -> int:
    con = duckdb.connect(str(config.WAREHOUSE_PATH))
    df = con.execute(
        f"""select f.posting_key, f.title, f.skills, t.description_text, t.boilerplate_lines
            from marts.fct_postings f join marts.dim_posting_text t using (posting_key)
            where f.is_open and not f.is_duplicate {"and f.is_data_ai" if only_data_ai else ""}"""
    ).df()
    vecs = embed([_doc(r.title, list(r.skills), r.description_text) for r in df.itertuples()])
    # The offline eval uses a posting as a stand-in resume, read the way the app reads a resume. Recording that
    # reading with the vectors lets a saved warehouse be re-scored later as it was built (evals/matcher.py).
    # A resume has no employer About section, so the stand-in skips the posting's boilerplate lines too.
    resume_skills = resume_side_skills([strip_lines(t, lines) for t, lines in
                                        zip(df["description_text"], df["boilerplate_lines"], strict=True)])
    emb = pd.DataFrame({"posting_key": df["posting_key"], "embedding": list(vecs), "resume_skills": resume_skills})
    con.execute("create schema if not exists ml")
    con.register("_emb", emb)
    con.execute(f"create or replace table ml.posting_embeddings as "
                f"select posting_key, embedding::FLOAT[{DIM}] as embedding, '{MODEL_NAME}' as model, "
                f"resume_skills::VARCHAR[] as resume_skills from _emb")
    con.close()
    print(f"embed: {len(emb):,} postings indexed with {MODEL_NAME} (+ resume-side skills)")
    return len(emb)


@dataclass(frozen=True)
class SkillFit:
    matched: int  # skills on both the resume and the posting
    listed: int  # skills the posting lists
    yours: int  # skills recognised in the resume

    @property
    def coverage(self) -> float:
        """Share of the posting's listed skills the resume has (the first version's whole skill score)."""
        return self.matched / self.listed if self.listed else 0.0

    @property
    def usage(self) -> float:
        """Share of the resume's skills the posting asks for."""
        return self.matched / self.yours if self.yours else 0.0

    @property
    def dice(self) -> float:
        """F1 of coverage and usage: a posting listing one or two skills can't be a perfect fit for a broad resume."""
        total = self.listed + self.yours
        return 2 * self.matched / total if total else 0.0


def skill_fit(resume_skills: set[str], posting_skills: Iterable[str] | None) -> SkillFit:
    listed = set(posting_skills) if posting_skills is not None else set()
    return SkillFit(matched=len(listed & resume_skills), listed=len(listed), yours=len(resume_skills))


def semantic_scale(cosine: float) -> float:
    """bge cosine for related texts sits ~0.5-0.9; rescale to ~0-1."""
    return max(0.0, min(1.0, (cosine - 0.5) / 0.5))


def hybrid_score(cosine: float, fit: SkillFit, method: str = "dice") -> float:
    if method not in METHODS:
        raise ValueError(f"unknown method {method!r}; expected one of {METHODS}")
    sem = semantic_scale(cosine)
    if method == "coverage":
        w_sem, w_cov = FIRST_VERSION_WEIGHTS
        return w_sem * sem + w_cov * (fit.coverage if fit.listed else 0.5)
    if method == "semantic" or fit.yours == 0:  # baseline, or no skills recognised in the resume
        return sem
    return W_SEMANTIC * sem + W_SKILLS * fit.dice


@dataclass
class Match:
    posting_key: str
    title: str
    company_name: str
    location: str | None
    url: str | None
    score: float
    semantic: float
    skill_fit: float
    skill_coverage: float
    n_matched: int
    n_listed: int
    matched_skills: list[str]
    missing_skills: list[str]
    salary: str | None


def rank_candidates(cand: pd.DataFrame, resume_skills: set[str], names: dict[str, str], top_k: int = 15,
                    method: str = "dice") -> list[Match]:
    """Score candidate postings (needs posting_key, title, company_name, location, url, skills,
    salary_min_usd, salary_max_usd, semantic), best first, one per company + title."""
    out = []
    for r in cand.itertuples():
        listed = list(r.skills) if r.skills is not None else []
        fit = skill_fit(resume_skills, listed)
        sal = (f"${r.salary_min_usd / 1000:,.0f}k-${r.salary_max_usd / 1000:,.0f}k"
               if pd.notna(r.salary_min_usd) and pd.notna(r.salary_max_usd) else None)
        out.append(Match(
            posting_key=r.posting_key, title=r.title, company_name=r.company_name, location=r.location, url=r.url,
            score=round(hybrid_score(float(r.semantic), fit, method), 4), semantic=round(float(r.semantic), 4),
            skill_fit=round(fit.dice, 3), skill_coverage=round(fit.coverage, 3), n_matched=fit.matched,
            n_listed=fit.listed, matched_skills=[names.get(s, s) for s in listed if s in resume_skills],
            missing_skills=[names.get(s, s) for s in listed if s not in resume_skills], salary=sal))
    out.sort(key=lambda m: m.score, reverse=True)
    seen, uniq = set(), []
    for m in out:  # same req posted in several cities -> show once
        if (m.company_name, m.title) not in seen:
            seen.add((m.company_name, m.title))
            uniq.append(m)
    return uniq[:top_k]


def match_resume(resume_text: str, con: duckdb.DuckDBPyConnection, top_k: int = 15,
                 role_families: list[str] | None = None, remote_only: bool = False,
                 seniorities: list[str] | None = None) -> tuple[list[Match], list[str]]:
    resume_skills = set(extract_skills("", resume_text))
    q = embed([resume_text[:4000]], prefix=QUERY_PREFIX)[0]
    filters, params = ["f.is_open", "not f.is_duplicate"], [q.tolist()]
    if role_families:
        filters.append("list_contains(?::VARCHAR[], f.role_family)")
        params.append(list(role_families))
    if remote_only:
        filters.append("f.is_remote")
    if seniorities:
        filters.append("list_contains(?::VARCHAR[], f.seniority)")
        params.append(list(seniorities))
    cand = con.execute(
        f"""select f.posting_key, f.title, f.company_name, coalesce(f.metro, f.location_raw) as location, f.url,
                   f.skills, f.salary_min_usd, f.salary_max_usd,
                   array_cosine_similarity(e.embedding, ?::FLOAT[{DIM}]) as semantic
            from ml.posting_embeddings e join marts.fct_postings f using (posting_key)
            where {' and '.join(filters)}
            order by semantic desc limit {N_CANDIDATES}""",
        params,
    ).df()
    names = dict(con.execute("select skill_id, skill_name from marts.dim_skills").fetchall())
    return rank_candidates(cand, resume_skills, names, top_k), [names.get(s, s) for s in sorted(resume_skills)]
