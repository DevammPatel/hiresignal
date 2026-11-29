"""Transform-text step: raw payload versions -> silver `postings_enriched`.

Incremental by (content_hash, EXTRACTOR_VERSION): only versions never enriched by the current
extractor are processed. Bumping EXTRACTOR_VERSION re-enriches history reproducibly.
Two parallel passes: parse every version, then read skills from its text minus the employer's boilerplate
(enrich/boilerplate.py), found across each company's live postings in between. The per-posting work is pure.
"""

from __future__ import annotations

import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime

import duckdb
import pyarrow as pa

from hiresignal import config, lake
from hiresignal.enrich.boilerplate import boilerplate_lines, find_boilerplate, strip_lines
from hiresignal.enrich.location import normalize_location
from hiresignal.enrich.salary import best_salary
from hiresignal.enrich.skills import extract_skills
from hiresignal.enrich.titles import is_data_ai, role_family, seniority, years_experience_min
from hiresignal.sources import SOURCES

TS = pa.timestamp("us", tz="UTC")
ENRICHED_SCHEMA = pa.schema(
    [
        ("content_hash", pa.string()), ("source", pa.string()), ("company_slug", pa.string()),
        ("company_key", pa.string()), ("job_id", pa.string()), ("extractor_version", pa.string()),
        ("enriched_at", TS), ("company_name", pa.string()), ("title", pa.string()),
        ("department", pa.string()), ("team", pa.string()), ("employment_type", pa.string()),
        ("location_raw", pa.string()), ("locations_all", pa.list_(pa.string())),
        ("workplace_type", pa.string()), ("is_remote", pa.bool_()), ("country_code", pa.string()),
        ("metro", pa.string()), ("region", pa.string()), ("published_at", TS), ("updated_at", TS),
        ("url", pa.string()), ("description_text", pa.string()), ("description_chars", pa.int32()),
        ("is_listed", pa.bool_()), ("role_family", pa.string()), ("is_data_ai", pa.bool_()),
        ("seniority", pa.string()), ("years_experience_min", pa.int32()), ("skills", pa.list_(pa.string())),
        ("boilerplate_lines", pa.list_(pa.int32())),
        ("ats_salary_min", pa.float64()), ("ats_salary_max", pa.float64()), ("ats_salary_currency", pa.string()),
        ("ats_salary_period", pa.string()), ("ats_salary_ranges_n", pa.int32()),
        ("text_salary_min", pa.float64()), ("text_salary_max", pa.float64()), ("text_salary_currency", pa.string()),
        ("text_salary_period", pa.string()), ("text_salary_snippet", pa.string()),
        ("parse_error", pa.string()),
    ]
)


def parse_one(row: tuple) -> dict:
    """Everything but skills, which wait for the company's boilerplate (see `run_enrich`)."""
    content_hash, source, slug, company_key, job_id, payload_json = row
    base = dict(content_hash=content_hash, source=source, company_slug=slug, company_key=company_key,
                job_id=job_id, extractor_version=config.EXTRACTOR_VERSION,
                enriched_at=datetime.now(UTC))
    try:
        cp = SOURCES[source].normalize(json.loads(payload_json), slug)
    except Exception as exc:  # noqa: BLE001 - quarantine, never crash the batch
        return {**base, "title": "", "parse_error": f"{type(exc).__name__}: {exc}"[:300], "skills": [],
                "boilerplate_lines": [], "locations_all": []}
    loc = normalize_location(cp.location_raw, cp.country_code, cp.workplace_type)
    fam = role_family(cp.title)
    sal = best_salary(cp.description_text, loc["country_code"])
    return {
        **base,
        **cp.model_dump(exclude={"source", "company_slug", "job_id", "country_code", "workplace_type",
                                 "description_text"}),
        "description_text": cp.description_text,
        "description_chars": len(cp.description_text),
        "workplace_type": loc["workplace_type"],
        "is_remote": loc["is_remote"],
        "country_code": loc["country_code"],
        "metro": loc["metro"],
        "region": loc["region"],
        "role_family": fam,
        "is_data_ai": is_data_ai(fam),
        "seniority": seniority(cp.title),
        "years_experience_min": years_experience_min(cp.description_text),
        "skills": [],
        "boilerplate_lines": [],
        "text_salary_min": sal.min_amount if sal else None,
        "text_salary_max": sal.max_amount if sal else None,
        "text_salary_currency": sal.currency if sal else None,
        "text_salary_period": sal.period if sal else None,
        "text_salary_snippet": sal.snippet[:300] if sal else None,
        "parse_error": None,
    }


def _skills(args: tuple[str, str, str]) -> list[str]:
    title, text, company_key = args
    return extract_skills(title, text, company_key)


def _live_hashes_sql() -> str | None:
    """Content hashes on each board's latest successful fetch: the postings live right now."""
    if not (lake.has_data("observations") and lake.has_data("fetch_log")):
        return None
    obs, log = lake.sql_path(lake.glob("observations")), lake.sql_path(lake.glob("fetch_log"))
    return f"""select distinct o.content_hash
               from read_parquet({obs}) as o
               join (select source, slug, max(run_id) as run_id from read_parquet({log})
                     where status = 'ok' group by source, slug) as l using (source, slug, run_id)"""


def reference_postings(batch: list[dict]) -> list[tuple]:
    """(company_key, title, role_family, description_text) of every live posting, taken from this batch or from
    versions this extractor enriched earlier. Without observations (a bare lake), the batch itself."""
    rows = [r for r in batch if not r.get("parse_error")]
    live_sql = _live_hashes_sql()
    if live_sql is None:
        ref = [(r["company_key"], r["title"], r["role_family"], r["description_text"], r["content_hash"]) for r in rows]
    else:
        live = {h for (h,) in duckdb.sql(live_sql).fetchall()}
        in_batch = {r["content_hash"] for r in rows}
        ref = [(r["company_key"], r["title"], r["role_family"], r["description_text"], r["content_hash"])
               for r in rows if r["content_hash"] in live]
        done_dir = lake.table_dir("postings_enriched", "silver") / f"v={config.EXTRACTOR_VERSION}"
        if done_dir.exists() and any(done_dir.glob("*.parquet")):
            done = lake.sql_path(done_dir / "*.parquet")
            ref += [r for r in duckdb.sql(
                f"""select distinct company_key, title, role_family, description_text, content_hash
                    from read_parquet({done}) where parse_error is null and content_hash in ({live_sql})"""
            ).fetchall() if r[4] not in in_batch]
    return [r[:4] for r in sorted(ref, key=lambda r: (r[0] or "", r[1] or "", r[4]))]


def pending_rows(full: bool = False) -> list[tuple]:
    payloads = lake.sql_path(lake.glob("payloads"))
    out_dir = lake.table_dir("postings_enriched", "silver") / f"v={config.EXTRACTOR_VERSION}"
    anti = ""
    if not full and out_dir.exists() and any(out_dir.glob("*.parquet")):
        done = lake.sql_path(out_dir / "*.parquet")
        anti = f"where content_hash not in (select content_hash from read_parquet({done}))"
    return duckdb.sql(
        f"""select content_hash, source, slug, company_key, job_id, payload_json
            from read_parquet({payloads}) {anti}"""
    ).fetchall()


def run_enrich(full: bool = False, workers: int | None = None) -> int:
    rows = pending_rows(full)
    if not rows:
        print("enrich: nothing new")
        return 0
    workers = workers or max(1, (os.cpu_count() or 2) - 1)
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(parse_one, rows, chunksize=200))
        boilerplate = find_boilerplate(reference_postings(results))
        parsed = [r for r in results if not r.get("parse_error")]
        texts = []
        for r in parsed:
            r["boilerplate_lines"] = boilerplate_lines(r["description_text"], boilerplate.get(r["company_key"]))
            texts.append((r["title"], strip_lines(r["description_text"], r["boilerplate_lines"]), r["company_key"]))
        for r, skills in zip(parsed, pool.map(_skills, texts, chunksize=200), strict=True):
            r["skills"] = skills
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lake.write_rows("postings_enriched", results, "", run_id, layer="silver", schema=ENRICHED_SCHEMA,
                    partition=f"v={config.EXTRACTOR_VERSION}")
    errs = sum(1 for r in results if r.get("parse_error"))
    stripped = sum(1 for r in parsed if r["boilerplate_lines"])
    print(f"enrich: {len(results):,} posting versions enriched ({errs} parse errors) with {workers} workers; "
          f"boilerplate found at {len(boilerplate)} companies, skipped in {stripped:,} versions")
    return len(results)
