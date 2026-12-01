import pytest

from hiresignal.llm.sql_agent import UnsafeSQL, validate_sql

ALLOWED = {"marts.fct_postings", "marts.dim_skills", "ml.salary_predictions"}


@pytest.mark.parametrize("sql", [
    "select count(*) from marts.fct_postings",
    "with x as (select * from marts.fct_postings) select role_family, count(*) from x group by 1",
    "select f.title, p.p50 from marts.fct_postings f join ml.salary_predictions p using (posting_key)",
])
def test_allows_safe_selects(sql):
    out = validate_sql(sql, ALLOWED)
    assert out.lower().startswith("select * from (") and out.endswith("limit 500")


@pytest.mark.parametrize("sql,reason", [
    ("drop table marts.fct_postings", "only SELECT"),
    ("delete from marts.fct_postings", "only SELECT"),
    ("select 1; drop table marts.fct_postings", "exactly one"),
    ("select * from read_csv('/etc/passwd')", "not allowed"),
    ("select * from read_parquet('s3://bucket/x.parquet')", "not allowed"),
    ("select * from information_schema.tables", "not allowed"),
    ("select * from main.secrets", "not allowed"),
    ("select getenv('HF_TOKEN')", "not allowed"),
    ("attach 'other.db' as o", "only SELECT"),
    ("copy (select 1) to '/tmp/x.csv'", "only SELECT"),
    ("select * from marts.not_a_table", "unknown table"),
])
def test_blocks_unsafe(sql, reason):
    with pytest.raises(UnsafeSQL, match=reason):
        validate_sql(sql, ALLOWED)
