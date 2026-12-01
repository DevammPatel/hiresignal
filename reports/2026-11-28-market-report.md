# Data & AI job market report — November 28, 2026

**29,008 open postings** from **269 companies**, of which **2,007 are data & AI roles**. Median disclosed data & AI pay: **$235k** (68% of postings disclose pay). Remote share: 19%.

![skills](assets/2026-11-28-skills.png)

## Skills in demand (all data & AI roles)
| Skill | Share of postings | Postings |
|---|---|---|
| Python | 65% | 1,311 |
| Machine learning | 62% | 1,239 |
| LLMs | 39% | 791 |
| AI agents | 33% | 664 |
| SQL | 32% | 647 |
| Statistics | 24% | 481 |
| ETL/ELT pipelines | 20% | 398 |
| PyTorch | 17% | 345 |
| AWS | 15% | 300 |
| Dashboards & data visualization | 15% | 299 |
| LLM evaluation | 14% | 287 |
| Deep learning | 14% | 272 |

## Top 3 skills by role family
- **AI engineering**: LLMs (59%), Python (59%), AI agents (59%)
- **Analytics engineering**: SQL (96%), Python (73%), dbt (73%)
- **Data analysis**: SQL (83%), Dashboards & data visualization (67%), Reporting (52%)
- **Data engineering**: Python (69%), ETL/ELT pipelines (58%), SQL (55%)
- **Data science**: Python (85%), SQL (77%), Statistics (71%)
- **ML engineering**: Machine learning (100%), Python (67%), LLMs (41%)
- **Research science**: Machine learning (74%), LLMs (53%), Python (53%)

![salaries](assets/2026-11-28-salaries.png)

## Pay by role family (annual USD, postings that disclose pay)
| Role family | Postings | 25th pct | Median | 75th pct |
|---|---|---|---|---|
| Research science | 207 | $223k | $306k | $440k |
| ML engineering | 369 | $200k | $251k | $287k |
| AI engineering | 316 | $194k | $230k | $278k |
| Data science | 221 | $171k | $221k | $264k |
| Data engineering | 152 | $161k | $210k | $266k |
| Analytics engineering | 35 | $148k | $195k | $221k |
| All other roles | 15,503 | $133k | $184k | $237k |
| Data analysis | 72 | $133k | $175k | $200k |

## Who is hiring (data & AI)
| Company | Open data & AI roles | Median pay |
|---|---|---|
| OpenAI | 151 | $366k |
| Anthropic | 127 | $362k |
| Waymo | 87 | $238k |
| SpaceX | 55 | $145k |
| Databricks | 48 | $224k |
| Pinterest | 48 | $271k |
| Airwallex | 40 | $236k |
| Reddit | 40 | $276k |
| Stripe | 40 | $205k |
| DoorDash | 37 | $202k |

## Skills that travel together (lift = how much more often than chance)
- NumPy + pandas: 33 postings, lift 20.3x
- Power BI + Tableau: 25 postings, lift 19.6x
- LangChain/LangGraph + LlamaIndex: 21 postings, lift 18.9x
- MySQL + PostgreSQL: 21 postings, lift 16.7x
- CUDA/GPU programming + vLLM/TensorRT serving: 24 postings, lift 15.7x
- pandas + scikit-learn: 35 postings, lift 13.6x
- NumPy + scikit-learn: 25 postings, lift 13.5x
- Looker + Tableau: 55 postings, lift 13.4x

## LinkedIn post draft
```text
I track 29,008 open tech jobs from 269 companies with a pipeline I built (free, rebuilt daily).
This week, across 2,007 data & AI roles:
• The most requested skills: Python (65%), Machine learning (62%), LLMs (39%).
• Highest-paid family: Research science (median $306k); data engineering median: $210k.
• NumPy and pandas show up together 20.3x more often than chance.
Method + code: <repo link>. Sample = companies on Greenhouse/Lever/Ashby, so it skews to tech scale-ups.
```

## Method & caveats
- Sources: public Greenhouse/Lever/Ashby job-board APIs + HN 'Who is hiring'. ~270 companies; skews to US tech scale-ups and AI labs (enterprises on Workday/Taleo are not covered).
- Skills: curated taxonomy (156 skills, regex + context rules, vendor self-mentions removed).
- Pay: ATS structured pay ranges first, else text-parsed ranges (98.8% precision vs ATS ground truth); annualised, converted with ECB FX rates; groups under 5 postings suppressed.
