# HireSignal

**Open job-market intelligence for data & AI roles: rebuilt daily, end to end, for $0/month.**

HireSignal ingests ~30,000 live job postings a day from 270+ tech companies, models them into a tested
warehouse, measures its own extraction accuracy against ground truth, predicts salaries with calibrated
uncertainty, and serves it all through an app with a resume matcher and a guarded "ask the data" assistant.

> One project, four job descriptions: **data engineering** (incremental CDC lake, SCD2, dbt with
> tests/contracts/unit tests), **analytics** (marts, dashboards, weekly report), **data science**
> (grouped-CV quantile model, conformal intervals, NMF archetypes, survival analysis) and
> **AI engineering** (embeddings + hybrid retrieval, structured LLM extraction, text-to-SQL with guardrails, evals).

<!-- After deploying, add: Live app · Open dataset · dbt docs (lineage) -->

## Results that are measured, not claimed

| What | Result |
|---|---|
| Coverage | **277 boards / 268 companies / ~29.5k postings** per run, 100% board success rate |
| Storage efficiency | Run 2 stored **8 new payloads for 29,528 postings** (content-addressed CDC) |
| Warehouse quality | **53 dbt tests on 18 models**: 51 data tests (incl. a layer-completeness test), 2 unit tests (SCD2 revert, failed-fetch safety), plus 2 enforced contracts |
| Salary parser vs ATS ground truth | **98.8% precision / 97.9% recall** on 11k labelled postings (v3 → v4 error analysis: 93.4% → 98.8%) |
| Salary model (unseen companies) | **17.0% median error** (14.8% on data & AI roles) vs 22.2% for a role × level lookup and 27.7% for a global median |
| Prediction intervals | Raw 80% interval covered 62.8% → **80.0% after conformal calibration** (honest, company-split check) |
| Skill extraction | Employer boilerplate (About us, benefits, legal: **36% of description text**) is detected per company and skipped. 6,917 postings had listed a skill only because of it; the OpenAI API ranked 10th for research scientists because Anthropic's About text cites GPT-3 |
| Resume matcher ranking | Vague postings (≤2 listed skills) in the top 10 cut from **28.5% to 1.3%**; same-family precision@10 **51.3% → 56.5%** (95% CI +4.1 to +6.3 pts) on all 1,394 eligible job descriptions used as stand-in resumes, each role family weighted equally. Adding research vocabulary lifted research roles by **6.3 pts** on identical queries |
| Code tests | **107 pytest tests** (parsers, title taxonomy, skills, employer boilerplate, location, adapters, SQL guardrails, matcher scoring and eval) |
| Cost | **$0**: GitHub Actions + Hugging Face Datasets + Streamlit Community Cloud + local ONNX embeddings |

## Architecture

```mermaid
flowchart LR
  subgraph Sources["Free, official sources"]
    GH[Greenhouse API<br/>+ pay_transparency]
    LV[Lever API]
    AB[Ashby API<br/>+ compensation]
    HN[HN Who is hiring]
    ECB[ECB FX rates]
  end
  subgraph Lake["Parquet lake (local / HF Hub)"]
    OBS[(observations<br/>1 row/posting/run)]
    PAY[(payloads<br/>only new content hashes)]
    LOG[(fetch_log)]
    SIL[(silver: postings_enriched<br/>versioned by extractor)]
  end
  subgraph Warehouse["DuckDB + dbt"]
    STG[staging views] --> INT[SCD2 versions<br/>lifecycle<br/>salaries USD] --> MART[fct_postings<br/>skill demand · co-occurrence<br/>salary bands · company hiring]
  end
  subgraph ML["Data science & AI"]
    SAL[quantile GBM<br/>+ conformal PI]
    NMF[skill archetypes]
    EMB[bge-small embeddings<br/>in DuckDB]
    LLM[LLM extraction +<br/>text-to-SQL guardrails]
  end
  Sources -->|hiresignal extract| OBS & PAY & LOG
  PAY -->|hiresignal enrich<br/>skills · salary · seniority · location| SIL
  OBS & LOG & SIL --> STG
  MART --> ML
  MART & ML --> APP[Streamlit app]
  MART --> REP[Weekly report<br/>+ LinkedIn draft]
```

Daily, a GitHub Actions cron runs `pull → extract → enrich → dbt build → train → evaluate → embed → evaluate-matcher → report → publish`.

## What each role will find here

**Data engineering**
- `src/hiresignal/extract.py`, `lake.py`: polite concurrent ingestion (retries, backoff, Retry-After, per-host limits),
  Hive-partitioned Parquet, **observations + content-addressed payloads** = CDC over snapshot-only APIs.
- `transform/models/intermediate/int_posting_versions.sql`: **SCD Type 2 via gaps-and-islands** (handles A→B→A).
- `int_posting_lifecycle.sql`: closure detection that **only trusts successful fetches** (a 5xx never fakes closures).
- `enrich/boilerplate.py`: finds each employer's **boilerplate** (lines repeated across its postings, sales roles
  included) so skills come from the job, not the About section (ADR 0012).
- dbt: sources with freshness SLAs, generic + singular tests, **unit tests**, **enforced contracts**, exposures, lineage docs.

**Analytics**
- Marts: skill demand + salary premium, skill co-occurrence (lift/Jaccard), salary bands with grouping-set rollups and
  small-n suppression, company hiring profiles, daily open/new/closed flows, pipeline run metrics.
- App pages: market overview, skills, salaries, companies, pipeline health. `reports/`: auto-generated weekly report.

**Data science**
- `ml/salary_model.py`: log-target quantile gradient boosting (p10/p50/p90), **GroupKFold by company**, baselines,
  grouped permutation importance, **conformalized quantile regression** for calibrated 80% intervals.
- `ml/archetypes.py`: NMF on the posting × skill matrix ("roles by what they need, not what they're called").
- `ml/survival.py`: Kaplan-Meier time-to-close with right-censoring (switches on once enough closures accumulate).

**AI engineering**
- `matching/matcher.py`: local ONNX embeddings (bge-small) stored **in DuckDB** (`FLOAT[384]` + `array_cosine_similarity`),
  hybrid score = 0.8 semantic + 0.2 skill fit (Dice overlap, explained as "6 of the 15 skills it lists"),
  "skills that would unlock the most roles".
- `llm/client.py`: one OpenAI-compatible client for Gemini / Groq / OpenRouter / Ollama free tiers, JSON mode +
  Pydantic validation + self-repair, rate limiting, usage accounting.
- `llm/sql_agent.py`: text-to-SQL with **defence in depth**: read-only DB, sqlglot AST validation (SELECT-only,
  allow-listed schemas, no file/URL table functions), enforced LIMIT, timeout, one self-correction round.
- `evals/salary_parser.py`: extractor evaluation against **free ground truth** (ATS structured pay), with an error taxonomy.
- `evals/matcher.py`: ranking evaluation **without hand labels** (job descriptions as stand-in resumes, their own
  company held out). It caught a flaw: vague postings filled a third of top-10 slots (ADR 0010). It also compares
  two builds **on identical queries** with paired, per-family bootstrap intervals (ADR 0011).

## Quickstart

```bash
uv sync --python 3.12          # install
uv run hiresignal run          # full pipeline (~10 min on a laptop; ~1 min of it is API calls)
uv run hiresignal app          # http://localhost:8501
uv run pytest                  # unit tests
```

Individual stages: `hiresignal extract | fx | enrich | build | freshness | docs | train | evaluate | embed |
evaluate-matcher | snapshot | report | llm-extract | label-sample | score-titles | pull | publish | app`.

Changing the skill list, the embedded text or the title rules? Measure it on the same queries, not on two runs'
headline numbers (a new skill also changes which postings qualify as queries):

```bash
uv run hiresignal snapshot                     # saves data/warehouse/baseline.duckdb
# edit, bump EXTRACTOR_VERSION in src/hiresignal/config.py, then rebuild on the same data:
uv run hiresignal run --skip-extract
uv run hiresignal evaluate-matcher --baseline data/warehouse/baseline.duckdb
```

Note: DuckDB allows one writer per file, so stop the app before re-running the pipeline locally (in production the
app runs elsewhere and reads the published build).

Optional LLM features: copy `.env.example` to `.env` and point `LLM_*` at any free OpenAI-compatible endpoint.

## Deploy for $0

1. Push to a **public** GitHub repo (unlimited Actions minutes for public repos).
2. Create a Hugging Face **dataset** repo; add `HF_TOKEN` (secret) and `HF_DATASET_REPO` (variable) to the GitHub repo.
3. Enable GitHub Pages (source: GitHub Actions) to host the dbt docs lineage site.
4. Deploy `app/streamlit_app.py` on Streamlit Community Cloud with `HF_DATASET_REPO` set: the app downloads the latest
   warehouse build on start.
5. `.github/workflows/daily.yml` now runs everything every morning.

## Honest limitations

- **Sampling bias**: companies on Greenhouse/Lever/Ashby skew to US tech scale-ups and AI labs; enterprises on
  Workday/Taleo are absent. Every page says so.
- **Pay disclosure bias**: salaries come from postings that disclose pay (pay-transparency states/countries).
- **Rule-based classifiers** are tuned on samples of real titles and unit-tested on every past mistake, but not
  yet scored against a hand-labelled gold set. The tooling is ready: `hiresignal label-sample` wrote 330 stratified
  titles to `reports/evals/title_gold_set.csv` (predictions hidden); fill `gold_family`, then `hiresignal score-titles`
  reports per-family precision/recall/F1 and the top confusions.
- **Survival analysis** needs a few weeks of daily snapshots before curves are published.
- **The matcher can't credit skills a posting doesn't name.** OpenAI and Anthropic write their AI-engineering postings
  as prose (about 4 recognised skills each, against 8.6 elsewhere), and the matcher deliberately gives skill-light
  postings less credit. For AI-engineering resumes it therefore trails its first version by 8 points; without those two
  employers the gap is under 3 (ADR 0010). Research roles had the same problem and now lead by 8 points, since the skill
  list learned research vocabulary. LLM extraction for skill-light postings would close the rest; it needs an LLM key.

## Design decisions

See [`docs/decisions.md`](docs/decisions.md): why official APIs instead of scraping, why CDC instead of snapshots,
why DuckDB + Parquet instead of a cloud warehouse, why grouped CV, why rules first and LLMs second, why skills skip
employer boilerplate.

## Repository layout

```
src/hiresignal/   sources/ (ATS + HN adapters) · extract.py · lake.py · enrich/ (text, skills, salary, titles, location)
                  ml/ (salary model, archetypes, survival) · matching/ · llm/ (client, extraction, sql agent)
                  evals/ · report.py · publish.py · cli.py
transform/        dbt project: seeds (companies, skill taxonomy) · staging · intermediate · marts · tests
app/              Streamlit app (7 pages)
reports/          generated market reports + evaluation results (committed, small)
scripts/          discover_boards.py: how the 277 boards were found (probe ~500 candidates x 3 ATS)
tests/            pytest suite
.github/workflows ci.yml (lint, tests, live smoke test) · daily.yml (cron pipeline, publish, docs)
```

MIT licensed. Job data belongs to the publishing companies; HireSignal stores only what their public job-board APIs serve.
