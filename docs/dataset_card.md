---
license: mit
language: [en]
tags: [jobs, labor-market, salaries, skills, duckdb, parquet]
pretty_name: HireSignal - open job-market data for data & AI roles
size_categories: [10K<n<100K]
configs:
  - config_name: postings
    default: true
    data_files: lake/silver/postings_enriched/**/*.parquet
  - config_name: daily_observations
    data_files: lake/raw/observations/**/*.parquet
---

# HireSignal

Job postings from about 260 tech companies, collected daily from the public job-board APIs of Greenhouse, Lever and
Ashby (plus Hacker News "Who is hiring"), with skills, salary, seniority and location extracted. Tracking began on
2026-12-03.

Code, tests and design decisions: https://github.com/DevammPatel/hiresignal

## What's inside

| Path | What it is |
|---|---|
| `warehouse/hiresignal.duckdb` | The finished warehouse, rebuilt daily. Start here. |
| `lake/raw/observations/` | One row per posting per run: what was listed, and when |
| `lake/raw/payloads/` | The original JSON, stored once per version of a posting |
| `lake/raw/fetch_log/` | One row per job board per run, including failures |
| `lake/silver/postings_enriched/` | Extracted fields, one row per version of a posting |
| `artifacts/salary_model.joblib` | The salary model behind the app |
| `meta/` | Test results and accuracy measurements of this build |

## Use it

```sql
-- in DuckDB, after downloading warehouse/hiresignal.duckdb and opening it
select role_family, count(*) as open_jobs, median(salary_mid_usd) as median_pay
from marts.fct_postings
where is_open and not is_duplicate and is_data_ai
group by 1 order by 2 desc;
```

## Read this before drawing conclusions

- **It is one segment of the market.** These companies are mostly US tech scale-ups and AI labs. Employers that use
  Workday or Taleo are missing.
- **Pay is only what employers disclose**, about 69% of data & AI postings.
- **"Closed" means taken down**, not necessarily filled.
- **Skills and seniority are read by rules** and can be wrong. Salary parsing agrees with the employers' own
  structured pay fields about 99% of the time.
- On 2026-12-14 there was no run. Changes from that day show up on the 15th.

The postings belong to the companies that published them. This dataset keeps only what their public job-board APIs serve.
