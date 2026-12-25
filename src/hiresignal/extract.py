"""Extract step (E of ELT): fetch every enabled board + HN, land raw data in the lake."""

from __future__ import annotations

import csv
import json
import time
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, date, datetime

from rich.console import Console

from hiresignal import config, lake
from hiresignal.http import PoliteClient
from hiresignal.sources import SOURCES
from hiresignal.sources.base import content_hash, touch_key

console = Console(stderr=True)
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def load_boards(only: set[str] | None = None, limit: int | None = None) -> list[dict]:
    with config.COMPANIES_CSV.open() as fh:
        boards = [r for r in csv.DictReader(fh) if r["enabled"].lower() == "true"]
    if only:
        boards = [b for b in boards if b["ats"] in only]
    return boards[:limit] if limit else boards


def new_run_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")


def _timed_fetch(client, source_name: str, slug: str):
    t0 = time.perf_counter()
    res = SOURCES[source_name].fetch(client, slug)
    return res, int((time.perf_counter() - t0) * 1000)


def run_extract(only: set[str] | None = None, limit: int | None = None, include_hn: bool = True) -> dict:
    run_id = new_run_id()
    now = datetime.now(UTC)
    dt = now.date().isoformat()
    boards = load_boards(only, limit)
    known = lake.known_hashes()
    # Greenhouse bumps `updated_at` on postings nobody edited: 73% of its "changes" in December 2026. Those keep the
    # version they already have, instead of storing the same text again and starting a fake new version.
    untouched = {name: lake.touch_keys(name, s.touch_field) for name, s in SOURCES.items() if s.touch_field}
    console.print(f"[bold]run {run_id}[/]: {len(boards)} boards, {len(known):,} known payload versions")

    jobs = [(b["ats"], b["slug"], b["company_key"]) for b in boards]
    if include_hn and (not only or "hackernews" in only):
        jobs.append(("hackernews", "latest", "hackernews"))

    fetch_log, observations, payloads = [], [], []
    seen_this_run: set[str] = set()
    with PoliteClient() as client, ThreadPoolExecutor(config.MAX_WORKERS) as pool:
        futs = {pool.submit(_timed_fetch, client, src, slug): (src, slug, key) for src, slug, key in jobs}
        for i, fut in enumerate(as_completed(futs), 1):
            src, slug, key = futs[fut]
            try:
                res, ms = fut.result()
            except Exception as exc:  # noqa: BLE001 - one bad board must never kill the run
                fetch_log.append(dict(run_id=run_id, fetched_at=now, source=src, slug=slug, company_key=key,
                                      status="error", http_status=None, n_jobs=0, n_new_payloads=0,
                                      duration_ms=None, error=str(exc)[:300]))
                continue
            source = SOURCES[src]
            n_new = 0
            for p in res.payloads:
                jid = source.job_id(p)
                h = content_hash(p, source.volatile_keys)
                payload_json = json.dumps(p, ensure_ascii=False, separators=(",", ":"))
                if source.touch_field and h not in known:
                    h = untouched[src].get(touch_key(payload_json, source.touch_field), h)
                observations.append(dict(run_id=run_id, observed_at=now, source=src, slug=res.slug,
                                         company_key=key, job_id=jid, content_hash=h))
                if h not in known and h not in seen_this_run:
                    seen_this_run.add(h)
                    n_new += 1
                    payloads.append(dict(run_id=run_id, fetched_at=now, source=src, slug=res.slug,
                                         company_key=key, job_id=jid, content_hash=h,
                                         payload_json=payload_json))
            fetch_log.append(dict(run_id=run_id, fetched_at=now, source=src, slug=res.slug, company_key=key,
                                  status=res.status, http_status=res.http_status, n_jobs=len(res.payloads),
                                  n_new_payloads=n_new, duration_ms=ms, error=res.error))
            if i % 50 == 0:
                console.print(f"  {i}/{len(jobs)} boards fetched, {len(observations):,} postings so far")

    lake.write_rows("fetch_log", fetch_log, dt, run_id)
    lake.write_rows("observations", observations, dt, run_id)
    lake.write_rows("payloads", payloads, dt, run_id)
    ok = sum(1 for r in fetch_log if r["status"] == "ok")
    summary = dict(run_id=run_id, boards=len(jobs), boards_ok=ok, postings=len(observations),
                   new_payloads=len(payloads),
                   errors=[(r["source"], r["slug"], r["status"]) for r in fetch_log if r["status"] != "ok"])
    console.print(f"[green]done[/]: {ok}/{len(jobs)} boards ok, {len(observations):,} postings observed, "
                  f"{len(payloads):,} new/changed payloads stored")
    return summary


def run_fx() -> int:
    """ECB euro reference rates: free, official, no API key. Stored as currency -> units per EUR."""
    run_id = new_run_id()
    with PoliteClient() as client:
        resp = client.get(ECB_URL)
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    rows = []
    for cube in root.iter():
        if cube.tag.endswith("Cube") and cube.get("time"):
            rate_date = date.fromisoformat(cube.get("time"))
            rows.append(dict(run_id=run_id, rate_date=rate_date, currency="EUR", per_eur=1.0))
            for c in cube:
                rows.append(dict(run_id=run_id, rate_date=rate_date, currency=c.get("currency"),
                                 per_eur=float(c.get("rate"))))
    lake.write_rows("fx_rates", rows, rows[0]["rate_date"].isoformat(), run_id)
    console.print(f"[green]fx[/]: {len(rows)} ECB rates for {rows[0]['rate_date']}")
    return len(rows)
