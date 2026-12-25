# Architecture decision records

Short ADRs: context → decision → consequences. Numbers come from the first build (2026-11-27).

## 0001 · Official job-board APIs, not scraping
**Context.** LinkedIn/Indeed prohibit scraping; scraped HTML breaks often. Greenhouse, Lever and Ashby expose
documented, unauthenticated job-board APIs designed for embedding. Greenhouse's `pay_transparency=true` and Ashby's
`includeCompensation=true` return **structured pay ranges**.
**Decision.** Use only those APIs (+ the free HN Algolia API and ECB FX rates). Boards were *discovered* by probing
~500 candidate slugs × 3 ATSs (`scripts/discover_boards.py`); 280 responded, 4 were wrong-company slug collisions
(e.g. `peak` = a physical-therapy chain) and were disabled by hand.
**Consequences.** Legal, stable and free; structured pay doubles as ground truth. Coverage is biased toward
companies on modern ATSs (stated on every page).

## 0002 · Observations + content-addressed payloads (CDC), not daily snapshots
**Context.** The APIs only return current state. Storing full snapshots daily = ~30k × 5 KB per day, mostly repeats.
**Decision.** Each run writes one tiny observation row per posting (posting key + content hash). The full payload
is written only when its hash has never been seen. A fetch log records every board's outcome.
**Consequences.** Run 2 stored 8 payloads for 29,528 postings. Every historical day can be rebuilt. Closure is
inferred only from *successful* fetches (unit-tested in dbt).

## 0003 · DuckDB + Parquet + dbt, not a cloud warehouse
**Context.** The budget is $0 and the data is ~100 MB compressed.
**Decision.** Parquet lake (local or Hugging Face Datasets), DuckDB as the engine, dbt-duckdb for modelling.
**Consequences.** Full build in ~10 s; the warehouse is a single file the app downloads. The same SQL would port to
Snowflake/BigQuery (dbt adapters) if volume grew 1000x.

## 0004 · Title taxonomy: ordered rules with explicit precedence
**Context.** Keyword matching misclassifies titles: "Data Center Technician" isn't data engineering, "Marketing Data
Scientist" isn't marketing, "Security Analyst" isn't a data analyst.
**Decision.** Five ordered rule passes: hard exclusions → strong role nouns → function exclusions → weak data
signals → other families. Each tuning round sampled real titles per family, and every mistake became a unit test.
**Consequences.** Explainable and fast. Not yet scored on a hand-labelled gold set (open item).

## 0005 · Salary model: grouped CV, quantiles, conformal calibration
**Context.** A random split leaks company pay levels across folds and flatters the score.
**Decision.** GroupKFold by company; company is not a feature; log target; p10/p50/p90 quantile GBMs; compare
against a global-median baseline and a role × level baseline; widen intervals with conformalized quantile regression.
Coverage is checked on companies unseen by both the model and the calibration.
**Consequences.** 17.3% median error vs 22.2% for the role × level baseline (27.7% for a global median). The raw 80% interval covered only 60.6%; the
calibrated one covers 80.2%. It's wide (~$136k), which is the honest uncertainty for an unseen employer.

## 0006 · Rules first, LLM second, everything evaluated
**Context.** Free LLM tiers are rate-limited; 30k postings a day would not fit, and LLMs can be confidently wrong.
**Decision.** Deterministic extractors handle all postings. The LLM handles fields rules can't do (sponsorship,
education, management) on a sample, with JSON mode + Pydantic + one self-repair, cached by content hash.
Both are scored against the same ATS ground truth.
**Consequences.** The salary parser went 93.4% → 98.8% precision via error analysis: 84% of errors were bare `$`
meaning CAD/AUD/SGD, fixed with location-aware currency resolution.

## 0007 · Text-to-SQL: never trust the model
**Decision.** Read-only connection with external access disabled; sqlglot AST checks (single SELECT, allow-listed
`marts`/`ml` tables, no `read_csv`/`glob`/`getenv`…); enforced LIMIT; timeout; one self-correction round on SQL
errors but never around a safety rejection. Guardrails are unit-tested with attack strings.

## 0008 · Vector search inside the warehouse
**Decision.** bge-small-en-v1.5 via fastembed (ONNX, CPU, free), vectors stored as DuckDB `FLOAT[384]`, queried with
`array_cosine_similarity`. A dedicated vector DB is unnecessary at ~2k–30k vectors. The match score blends semantic
similarity with a skill-fit term so every recommendation is explainable (definition and weights: ADR 0010).

## 0009 · Let tests discover reality, then encode it
**Context.** A `days_listed` range test failed on 7 postings listed for 10-17 years. They were real: evergreen
requisitions (e.g. a Palantir posting first published in 2009, still open).
**Decision.** Keep the warning-level test, add an `is_evergreen` flag, exclude those postings from time-to-fill
statistics. Same spirit: a singular test asserts every current posting version has an enrichment row, because
`fct_postings` inner-joins the layers and a gap would otherwise drop postings silently.
**Consequences.** Data surprises become documented features instead of silent filters.

## 0010 · Matcher skill score: two-sided overlap, chosen by an offline eval
**Context.** The first matcher scored 0.65 × meaning + 0.35 × the share of a posting's listed skills the resume
has. A posting listing one or two of your skills therefore scored a perfect 100%: for a sample data-engineer resume,
a vague Hacker News post came first, above a Data Engineer role matching 6 of the resume's 7 skills.
**Decision.** Built an eval that needs no hand labels: 280 real job descriptions (40 per role family, company boards
only) used as stand-in resumes, each with its own company removed from the candidates, plus 7 invented resumes. A
result is relevant when it is in the query's role family (adjacent families get partial nDCG credit). Replaced
coverage with the Dice overlap 2|M| / (|resume skills| + |posting skills|), the F1 of "their skills you have" and
"your skills they use", at weight 0.2: the smallest weight that reaches the stand-in precision plateau, before
tool-heavy postings from neighbouring families start crowding the hand-written resumes' results.
**Consequences.** Thin results (≤2 listed skills) in the top 10: 36.7% → 2.4%. Same-family precision@10: 50.7% →
54.6% (95% CI +1.9 to +5.9 pts; better on 118 queries, worse on 76). Skills shared per result: 3.1 → 4.9. Meaning
alone scores 48.2%, so the skill term earns its place. Costs: data-analysis stand-ins fell from 32% to 27%. The
cause is the skill list, not the postings: it lacked the core of analyst work (dashboards, BI, reporting,
KPIs), so analyst postings looked thin (fixed: see the update below). Seven hand-written resumes are too few to
separate the versions. The eval runs daily after `embed` and writes `reports/evals/matcher.json`.
**Update (extractor 2026.11.27-8).** Added seven skills for analyst work: dashboards & data visualization, BI,
reporting, spreadsheets, KPIs, cohort/funnel/retention analysis and data storytelling (149 skills). The change is
additive: no posting lost or gained an existing skill. Analyst postings went from 6.5 to 8.9 recognised skills.
The first BI pattern also fired inside "Power BI", double-counting it; it now skips that case. Patterns
also cover resume phrasing in the past tense ("presented insights", "automated weekly reports"). Measured on
identical queries (all 1,362 postings eligible as stand-ins, answered by both builds): data-analysis precision
29.6% → 32.0% (+2.4 pts, 95% CI −0.1 to +4.9), and the two-sided score now beats the first version for analysts
(+3.6 pts, CI +0.4 to +6.7) where it trailed before (−1.9 pts). Overall precision is unchanged (61.0% → 60.9%);
data science dipped 0.9 pts (not significant). Lesson: the daily eval samples its stand-ins from postings with
≥ 6 recognised skills, so changing the skill list also changes the sample. Between the two runs, per-family
numbers moved by up to 7 points (AI engineering 69.8% → 62.5%) only because the queries differed. Compare builds
on the same queries, not on two runs' headline numbers. The eval now does this itself (ADR 0011).
**Update (why dice trails for AI engineering and research).** On every eligible query (ADR 0011) dice trails
coverage for AI engineering (−2.0 pts) and research science (−1.5). A diagnostic re-ran the eval's ranking
(reproducing its numbers exactly) and changed one ingredient at a time. The cause is one employer. OpenAI writes its
postings as prose and names few tools: its 130 AI-engineering, research and ML postings list 3.9 recognised skills
(28.5% list ≤ 2), against 8.4 (7.4%) for the other 1,177 postings in those families. Coverage scored a posting naming
two of the resume's skills as a perfect fit, so it surfaced these postings, and for AI and research resumes they
happen to be in the right family. Dice doesn't trust a two-skill posting. Among the results the two scores swap, dice
gives up 291 same-family OpenAI results for AI-engineering queries and gains 240 from all other companies (research:
−211 vs +192). With OpenAI's 151 postings removed from the index, dice ties coverage for AI engineering (+0.5 pts, 95%
CI −1.8 to +2.9) and leads by 10.5 for research (CI +7.1 to +13.8). Across all queries, the more skill-light a query's
own family is than the rest of its candidates, the more dice loses (r = +0.31). A second, separate gap: the skill list
lacks research vocabulary, such as post-training (35% of research postings, 10% of ML engineering), publications
(39%), multimodal (36%), "RL" (26%), interpretability (22%) and distributed training (18%). Simulating 7 such skills
(plus "RL" as another name for reinforcement learning) lifts research precision from 53.7% to 57.3% (+3.6 pts, CI +1.0 to +6.3), with no family significantly worse. Ruled
out:
* Other formulas and weights (coverage, Ochiai and dice at 0.1–0.5): AI engineering wants more skill weight and
  research less, and the settings that help both bring vague postings back.
* IDF-weighted overlap: AI engineering −1.1, data science −3.0, because "LLM" and "agents" are among the most common
  skills in this index.
* Customer-facing and retrieval terms: AI engineering +0.2.
* Counting vendors' own products for matching: +0.03 overall.

Dice stays. The remaining AI-engineering gap is the cost of not trusting two-skill postings, and it is within noise.
The research terms were chosen on this data, so +3.6 is an upper estimate until a rebuild is compared with
`--baseline`.
**Update (research vocabulary, extractor 2026.11.28-2).** Checking each candidate alias on real postings first showed
that most of the hits were employer boilerplate ("multimodal" and "interpretability" in all 634 Anthropic postings),
so boilerplate is now skipped before skills are read (ADR 0012). The same check narrowed the aliases. Bare
"publications" also matched printed brand publications and French tender notices, "DPO" the Data Protection Officer,
"PPO" health plans, "distillation" cryogenic distillation columns, "peer-reviewed" code review, and "co-authored"
pull requests. Seven skills were added: post-training, pretraining, multimodal models, distributed training,
interpretability & explainability, research publications and inference optimization (156 in total).
Reinforcement learning now also matches "RL" and "RLVR". The change is additive: no posting lost a skill, and
research postings went from 5.6 to 6.9 recognised skills. On the same 1,394 queries, compared with the boilerplate
build, research precision rose from 54.3% to 60.6% (+6.3 pts, 95% CI +3.7 to +8.9), above the simulated +3.6. No
family is significantly worse (ML engineering −0.2, CI −0.9 to +0.5), and vague results fell from 2.3% to 1.3%. Both
changes together, against the previous build on 1,422 queries: +1.9 pts (CI +1.4 to +2.5); research +7.2, data science
+1.8, data analysis +1.5, data engineering +1.2. NMF now finds a research archetype (reinforcement learning +
post-training + publications).

Within the new build, dice beats the first version for research by 8.3 points. For AI engineering, though, the first
version's lead grew from 2.0 to 8.2 points (CI 6.0 to 10.5), while dice's own AI-engineering precision held
(+0.7 against the previous build, CI −0.3 to +1.6). The cause is the boilerplate fix: it took the OpenAI API off every
Anthropic posting, leaving Anthropic's 54 AI-engineering postings as skill-light as OpenAI's 89 (3.5 and 4.0 recognised
skills, against 8.6 elsewhere). The first version favours skill-light postings: 38% of its top 10 for AI-engineering
queries list ≤ 2 skills (dice: 2%), and half of its same-family results come from these two labs. Without both labs
in the index, the gap is 2.8 points (CI 0.4 to 5.4). Dice stays, because that lead comes from vague postings that
happen to be in the right family. What would help these roles is reading prose postings better: LLM extraction for
postings with few recognised skills (ADR 0006), which needs an LLM key.

## 0011 · Matcher eval: every eligible query, and builds compared on the same queries
**Context.** The daily eval drew 40 stand-in resumes per role family with a fixed seed. A fixed seed doesn't fix
the sample: when one posting enters or leaves a family, the whole draw changes, and a new skill changes which
postings qualify (≥ 6 recognised skills). On the same data, AI-engineering precision read 69.8% in one run and
62.5% in the next purely because the queries differed (ADR 0010). A fair comparison of two builds also needs each
build's own reading of the stand-in resumes, and a saved warehouse held the postings' skills but not that reading
(the resume path reads the description without the title or the vendor rule).
**Decision.** No sampling: every company-board posting in the index with ≥ 6 recognised skills is a query (1,362
today), and headline numbers weigh each role family the same, as the balanced sample did. `embed` records the
resume path's reading of each posting (`ml.posting_embeddings.resume_skills`) next to its vector, so a saved
warehouse can be scored later as it was built. `hiresignal snapshot` saves the warehouse before a change;
`evaluate-matcher --baseline` then ranks the same queries with both builds using the current scoring code. A query
must be in both indexes with the same text and role family, and eligible in either build, so a change that makes
postings eligible keeps them. Paired differences get a bootstrap interval resampled within each family.
**Consequences.** On the full query set the dice-vs-coverage gain is +5.4 pts (95% CI +4.3 to +6.4), an interval
half as wide as the sample's. It also shows what the sample hid: dice trails the first version for AI engineering
(−2.0 pts) and research science (−1.5 pts), neither significant; both trace to one employer's prose-style
postings (ADR 0010, second update). Research has since moved ahead; AI engineering has fallen further behind
(ADR 0010, third update). The built-in comparison reproduced the one-off
analyst-skills check query by query (1,362 queries × 3 methods), and a build compared with its own snapshot shows
no change. Costs: the eval takes ~3 minutes on a laptop, mostly embedding the 1,362 query texts; recording resume-side
skills adds ~8 s to `embed`; a snapshot is a ~105 MB local file (not published). Hand-written resumes stay out of
build comparisons (only the current extractor can read them), and builds with different embedding models are
refused rather than compared.

## 0012 · Skills come from the job, not the employer's boilerplate
**Context.** Every posting carries text its employer repeats everywhere: About us, mission, benefits, legal notices.
On the 2026-11-27 data that was 36% of all description characters, and 6,917 of 29,528 open postings listed a skill
only because of it. Taglines such as "the agentic enterprise" gave "AI agents" to 3,331 of the 7,051 postings that
listed it. Anthropic's About paragraph names its earlier work on GPT-3, so all 634 Anthropic postings, sales roles
included, listed the OpenAI API, which made it the 10th most-demanded skill for research scientists (18.3% of their
postings). Databricks' and MongoDB's About text added Spark, data governance and the three big clouds to every posting.
It surfaced while adding research vocabulary (ADR 0010): "multimodal" and "interpretability" were in all 634
Anthropic postings, "pre-training" in 94% of Together AI's and conference names in all of Lambda's, each time
from one About paragraph.
**Decision.** Enrichment finds each company's boilerplate across its live postings, then reads skills from the rest
(`enrich/boilerplate.py`). A line is boilerplate when it appears in at least half of a company's distinct job titles
(companies with ≥ 5 titles) and in at least one non-technical role (sales, legal, operations, ...): if the sales
postings carry a line, it describes the company. Requirement lines shared only by technical roles stay, and a job
reposted in ten cities counts once. The stored text is untouched (salary parsing and LLM extraction still read all
of it): `dim_posting_text.boilerplate_lines` records the skipped lines, and the matcher's stand-in resumes skip them
too, since a resume has no About section. Alternatives, checked on the same postings:
* A 30% bar starts removing shared requirement lines (Astronomer's "background in data orchestration or Airflow").
* A 70% bar misses real About text (Zoox, Zscaler, Fivetran).
* Also counting any line found in ≥ 20 titles (to catch a sub-brand's template) removes standard requirement lines that
  SpaceX, Cloudflare and Databricks reuse across dozens of roles.
* "Seen in ≥ 3 role families" instead of "seen in a non-technical role" is nearly identical but misses Pinecone's
  and Atlan's About text.
* Cutting the section under an "About <company>" heading misses unheaded intros (Yugabyte's first paragraph) and
  legal and benefits blocks.

**Consequences.** 241 companies have boilerplate. Data & AI postings list 8.38 recognised skills instead of 8.65.
The OpenAI API drops from 18.3% of research postings to 0.4% (AI engineering: 12.3% to 1.0%), and "AI agents" from
38.5% to 33.1% across data & AI roles. On the same 1,362 queries (ADR 0011), the matcher's same-family precision
rises from 54.6% to 55.4% (+0.9 pts, 95% CI +0.4 to +1.3; better on 196 queries, worse on 106). No family gets
worse; data science (+1.8), data analysis (+1.3) and ML engineering (+0.8) improve significantly on their own.
Enrichment now runs in two parallel passes (parse, then skills), with a ~6 s boilerplate search in between. A side
effect: Anthropic's postings are now as skill-light as OpenAI's, which widens the first matcher version's lead for AI
engineering (ADR 0010, third update). Limits:
* Handshake runs two templates. Its AI unit's About paragraph is in 44% of its titles, under the bar, so it stays.
* Daily runs enrich only new versions, so when a company's boilerplate changes, older versions keep their reading
  until the next full re-enrich.

## 0013 · Time to close: count a posting only from when we started watching it
**Context.** The survival curves switched on by themselves once enough postings had closed, and said a data & AI
posting stays up for a median of 274 days. That is wrong. On the first day of tracking, 1,976 data & AI postings were
already open, some for hundreds of days. The first version treated them as if we had watched them since they were
published. But similar postings that closed earlier had already disappeared, so only the survivors were counted (left
truncation).
**Decision.** Kaplan-Meier with delayed entry (`ml/survival.py`): a posting counts as "at risk" only from the age at
which we first saw it. Curves stop where fewer than 20 postings are being watched, and carry 95% intervals. Postings
whose whole board vanished are censored, not closed (ADR 0014).
**Consequences.** The median is 57 days. Two checks support it. First, the 382 data & AI postings watched from their
first days need no correction and agree with it:

| Still open after | First version | Corrected | Watched from the start |
|---|---|---|---|
| 7 days | 98% | 91% | 91% |
| 14 days | 97% | 83% | 86% |
| 20 days | 95% | 76% | 78% |

Second, a simulated market with a known median of 50 days, watched for 30 days, is recovered to within 5 days, while the
first version more than doubles it (`tests/test_survival.py`). Limit: "closed" means taken down, not filled.

## 0014 · What three weeks of daily runs taught the change tracking
**Context.** Two rules that looked right on day one were not.
* *Every byte counts as a change.* Greenhouse bumps `updated_at` on postings nobody edited. That was 28,644 of its
  39,345 "changes" (73%) between 3 and 25 December. Each one stored a full copy and started a fake version.
* *Never trust a failed fetch.* That is right for timeouts, but a 404 is an answer. Abnormal Security's board has been
  gone since 5 December, and its 84 postings were still counted as open three weeks later.

**Decision.** A payload that differs from a stored one only in its touch timestamp keeps the stored version's hash
(`lake.touch_keys`). Mapping to the existing hash, rather than changing the hash formula, means no posting looks edited on
the day of the switch. A board that answers 404 on three runs since it last worked is gone: its postings close with
`closed_reason = 'board_removed'`, which the market and survival numbers leave out of "closed". Seven dead boards are
switched off in the seed. Their companies stay in `dim_companies` with `is_tracked = false`.
**Consequences.** Fake versions stored before the switch stay in the history, so `n_versions` overstates edits for
postings from December 2026.

## 0015 · The app follows the published build
**Context.** The hosted app downloaded the warehouse once and kept it until the next restart, so it would have shown
the same jobs for weeks. The pipeline published in three separate commits, so it could also pair a new warehouse with an
old model. And one of the first 22 scheduled runs failed because the Hub hadn't yet registered a file it had just
received.
**Decision.** Publishing is one commit, retried with fresh uploads. The app checks for a new commit hourly and downloads
each build into its own folder (`builds.py`). If the Hub is down it keeps the last one. Reading needs no settings, because
the dataset is public. The hosted app installs its own short requirements file, pinned to the lock file, since the
salary model is a pickle. CI rehearses exactly that: clean environment, published data, every page opened. All pages
share one locked-down read-only connection: DuckDB refuses a second one with different settings, which broke the SQL
console for anyone who had opened another page first.
