"""Ask-the-data: natural language -> SQL over the warehouse, with guardrails that do not trust the LLM.

Defence in depth (any one layer failing is caught by the next):
  1. The DuckDB connection is opened READ-ONLY, external access + extension loading disabled.
  2. sqlglot parses the SQL: exactly one statement, SELECT/WITH only, no DDL/DML/PRAGMA/COPY/ATTACH.
  3. Only allow-listed tables (marts.*, ml.*) may be referenced; file/URL table functions
     (read_csv, read_parquet, glob, ...) are rejected.
  4. A LIMIT is always enforced and queries are interrupted after a timeout.
  5. On a SQL error the model gets ONE self-correction attempt with the error message.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import duckdb
import pandas as pd
import sqlglot
from sqlglot import exp

from hiresignal import config
from hiresignal.llm.client import LLMClient

ALLOWED_SCHEMAS = {"marts", "ml"}
MAX_ROWS = 500
TIMEOUT_S = 10
BLOCKED_FUNCS = ("read_", "glob", "getenv", "http", "sniff_csv", "parquet_", "query", "duckdb_", "pragma",
                 "load", "install", "attach", "copy", "export", "import", "system", "shell", "iceberg_", "delta_scan")
FORBIDDEN_NODES = tuple(getattr(exp, n) for n in (
    "Insert", "Update", "Delete", "Drop", "Create", "Alter", "Command", "Copy", "Pragma", "Set", "Attach",
    "Detach", "Use", "Merge", "TruncateTable", "Transaction", "Commit", "Rollback", "Describe", "Install",
    "Load") if hasattr(exp, n))


class UnsafeSQL(ValueError):
    pass


def validate_sql(sql: str, allowed_tables: set[str] | None = None) -> str:
    """Return a safe, LIMIT-ed version of `sql` or raise UnsafeSQL explaining why."""
    try:
        stmts = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as e:
        raise UnsafeSQL(f"could not parse SQL: {e}") from e
    if len(stmts) != 1:
        raise UnsafeSQL("exactly one statement is allowed")
    tree = stmts[0]
    if not isinstance(tree, (exp.Select, exp.Union, exp.Intersect, exp.Except, exp.With)):
        raise UnsafeSQL(f"only SELECT queries are allowed (got {type(tree).__name__})")
    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise UnsafeSQL(f"forbidden operation: {type(node).__name__}")
        if isinstance(node, (exp.Anonymous, exp.Func)):
            name = (node.name if isinstance(node, exp.Anonymous) else node.sql_name()).lower()
            if any(name.startswith(b) for b in BLOCKED_FUNCS):
                raise UnsafeSQL(f"function not allowed: {name}")
    ctes = {c.alias_or_name.lower() for c in tree.find_all(exp.CTE)}
    for t in tree.find_all(exp.Table):
        if isinstance(t.this, (exp.Func, exp.Anonymous)):
            raise UnsafeSQL("table functions are not allowed")
        name = t.name.lower()
        schema = (t.db or "").lower()
        if not schema and name in ctes:
            continue
        if schema not in ALLOWED_SCHEMAS:
            raise UnsafeSQL(f"table '{t.sql()}' is not allowed; use marts.* or ml.* tables")
        if allowed_tables is not None and f"{schema}.{name}" not in allowed_tables:
            raise UnsafeSQL(f"unknown table {schema}.{name}")
    return f"select * from ({tree.sql(dialect='duckdb')}) as q limit {MAX_ROWS}"


def readonly_connection(path: Path | None = None) -> duckdb.DuckDBPyConnection:
    """The app uses this one connection for every page: DuckDB refuses a second one with other settings."""
    return duckdb.connect(str(path or config.WAREHOUSE_PATH), read_only=True,
                          config={"enable_external_access": False, "autoload_known_extensions": False,
                                  "autoinstall_known_extensions": False, "memory_limit": "1GB"})


def run_with_timeout(con: duckdb.DuckDBPyConnection, sql: str, timeout_s: float = TIMEOUT_S) -> pd.DataFrame:
    timer = threading.Timer(timeout_s, con.interrupt)
    timer.start()
    try:
        return con.execute(sql).df()
    finally:
        timer.cancel()


def schema_context(con: duckdb.DuckDBPyConnection) -> tuple[str, set[str]]:
    rows = con.execute(
        """select table_schema, table_name, string_agg(column_name || ' ' || data_type, ', ' order by ordinal_position)
           from information_schema.columns where table_schema in ('marts', 'ml')
           group by 1, 2 order by 1, 2"""
    ).fetchall()
    lines = [f"{s}.{t}({cols})" for s, t, cols in rows]
    return "\n".join(lines), {f"{s}.{t}" for s, t, _ in rows}


GUIDE = """Notes:
- marts.fct_postings is one row per job posting. Filter `is_open and not is_duplicate` for the current market.
- is_data_ai = data/AI role families: data_engineering, analytics_engineering, data_science, data_analysis,
  ml_engineering, ai_engineering, research_science. salary_*_usd are annualised USD (nullable).
- skills is a VARCHAR[] of skill_ids; join marts.bridge_posting_skills / marts.dim_skills for names.
- Use DuckDB SQL. Return JSON: {"sql": "...", "explanation": "one sentence"}."""


@dataclass
class Answer:
    question: str
    sql: str | None
    explanation: str
    data: pd.DataFrame | None
    error: str | None = None
    attempts: int = 1


def ask(question: str, client: LLMClient | None = None, con: duckdb.DuckDBPyConnection | None = None) -> Answer:
    client = client or LLMClient(min_interval_s=0)
    con = con or readonly_connection()
    ctx, allowed = schema_context(con)
    msgs = [{"role": "system", "content": f"You write DuckDB SQL for an analytics warehouse.\nTables:\n{ctx}\n{GUIDE}"},
            {"role": "user", "content": question}]
    last_err = None
    for attempt in (1, 2):
        out = client.chat(msgs, json_mode=True, max_tokens=4000)  # reasoning models spend tokens before answering
        try:
            import json

            payload = json.loads(out.strip().strip("`").removeprefix("json"))
            sql, why = payload.get("sql", ""), payload.get("explanation", "")
            safe = validate_sql(sql, allowed)
            df = run_with_timeout(con, safe)
            return Answer(question, sql, why, df, attempts=attempt)
        except UnsafeSQL as e:  # never retry around a safety rejection
            return Answer(question, locals().get("sql"), "", None, error=f"blocked: {e}", attempts=attempt)
        except Exception as e:  # noqa: BLE001 - SQL/runtime error -> one self-correction attempt
            last_err = str(e)[:400]
            msgs += [{"role": "assistant", "content": out},
                     {"role": "user", "content": f"That failed with: {last_err}. Fix the SQL. JSON only."}]
    return Answer(question, None, "", None, error=last_err, attempts=2)
