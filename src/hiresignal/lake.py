"""The data lake: immutable, append-only, Hive-partitioned Parquet.

    data/lake/raw/fetch_log/dt=YYYY-MM-DD/run_<id>.parquet     one row per board per run
    data/lake/raw/observations/dt=.../run_<id>.parquet         one row per posting per run (tiny)
    data/lake/raw/payloads/dt=.../run_<id>.parquet             full JSON, ONLY for unseen content hashes
    data/lake/raw/fx_rates/dt=.../run_<id>.parquet             ECB reference FX rates
    data/lake/silver/postings_enriched/v=<extractor>/run_<id>.parquet

Observations + content-addressed payloads = change-data-capture over snapshot-only APIs: storage
grows with *changes*, not with days x postings, yet every daily state can be reconstructed.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq

from hiresignal import config
from hiresignal.sources.base import touch_key_pattern

TS = pa.timestamp("us", tz="UTC")

SCHEMAS: dict[str, pa.Schema] = {
    "fetch_log": pa.schema(
        [
            ("run_id", pa.string()),
            ("fetched_at", TS),
            ("source", pa.string()),
            ("slug", pa.string()),
            ("company_key", pa.string()),
            ("status", pa.string()),
            ("http_status", pa.int32()),
            ("n_jobs", pa.int32()),
            ("n_new_payloads", pa.int32()),
            ("duration_ms", pa.int32()),
            ("error", pa.string()),
        ]
    ),
    "observations": pa.schema(
        [
            ("run_id", pa.string()),
            ("observed_at", TS),
            ("source", pa.string()),
            ("slug", pa.string()),
            ("company_key", pa.string()),
            ("job_id", pa.string()),
            ("content_hash", pa.string()),
        ]
    ),
    "payloads": pa.schema(
        [
            ("run_id", pa.string()),
            ("fetched_at", TS),
            ("source", pa.string()),
            ("slug", pa.string()),
            ("company_key", pa.string()),
            ("job_id", pa.string()),
            ("content_hash", pa.string()),
            ("payload_json", pa.string()),
        ]
    ),
    "fx_rates": pa.schema(
        [
            ("run_id", pa.string()),
            ("rate_date", pa.date32()),
            ("currency", pa.string()),
            ("per_eur", pa.float64()),
        ]
    ),
}


def table_dir(table: str, layer: str = "raw") -> Path:
    return config.LAKE_DIR / layer / table


def write_rows(table: str, rows: list[dict], dt: str, run_id: str, layer: str = "raw",
               schema: pa.Schema | None = None, partition: str | None = None) -> Path | None:
    if not rows:
        return None
    schema = schema or SCHEMAS[table]
    tbl = pa.Table.from_pylist(rows, schema=schema)
    part = partition or f"dt={dt}"
    out = table_dir(table, layer) / part / f"run_{run_id}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(tbl, out, compression="zstd", compression_level=6)
    return out


def glob(table: str, layer: str = "raw") -> str:
    return str(table_dir(table, layer) / "**" / "*.parquet")


def has_data(table: str, layer: str = "raw") -> bool:
    d = table_dir(table, layer)
    return d.exists() and any(d.rglob("*.parquet"))


def sql_path(p: str | Path) -> str:
    """Quote a filesystem path for use inside a DuckDB SQL string literal."""
    return "'" + str(p).replace("'", "''") + "'"


def query(sql: str) -> duckdb.DuckDBPyRelation:
    return duckdb.sql(sql)


def known_hashes() -> set[str]:
    """Content hashes already stored. Parquet column projection makes this cheap even remotely."""
    if not has_data("payloads"):
        return set()
    rows = duckdb.sql(f"select distinct content_hash from read_parquet({sql_path(glob('payloads'))})").fetchall()
    return {r[0] for r in rows}


def touch_keys(source: str, touch_field: str) -> dict[str, str]:
    """Touch key (see `sources.base.touch_key`) -> the latest stored content hash with that content."""
    if not has_data("payloads"):
        return {}
    rows = duckdb.sql(f"""
        select md5(regexp_replace(payload_json, {sql_path(touch_key_pattern(touch_field))}, '', 'g')) as k,
               arg_max(content_hash, run_id)
        from read_parquet({sql_path(glob("payloads"))}) where source = '{source}' group by k""").fetchall()
    return dict(rows)
