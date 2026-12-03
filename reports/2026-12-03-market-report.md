# Data & AI job market report — December 03, 2026

**28,816 open postings** from **265 companies**, of which **1,980 are data & AI roles**. Median disclosed data & AI pay: **$235k** (68% of postings disclose pay). Remote share: 19%.

![skills](assets/2026-12-03-skills.png)

## Skills in demand (all data & AI roles)
| Skill | Share of postings | Postings |
|---|---|---|
| Python | 65% | 1,283 |
| Machine learning | 62% | 1,230 |
| LLMs | 41% | 802 |
| AI agents | 34% | 678 |
| SQL | 32% | 626 |
| Statistics | 23% | 458 |
| ETL/ELT pipelines | 20% | 387 |
| PyTorch | 17% | 346 |
| AWS | 15% | 306 |
| LLM evaluation | 14% | 286 |
| Dashboards & data visualization | 14% | 281 |
| Deep learning | 14% | 278 |

## Top 3 skills by role family
- **AI engineering**: LLMs (61%), AI agents (60%), Python (60%)
- **Analytics engineering**: SQL (96%), Python (78%), dbt (74%)
- **Data analysis**: SQL (82%), Dashboards & data visualization (70%), Reporting (52%)
- **Data engineering**: Python (67%), ETL/ELT pipelines (57%), SQL (54%)
- **Data science**: Python (85%), SQL (75%), Statistics (70%)
- **ML engineering**: Machine learning (100%), Python (66%), PyTorch (42%)
- **Research science**: Machine learning (73%), LLMs (54%), Python (52%)

![salaries](assets/2026-12-03-salaries.png)

## Pay by role family (annual USD, postings that disclose pay)
| Role family | Postings | 25th pct | Median | 75th pct |
|---|---|---|---|---|
| Research science | 206 | $214k | $300k | $440k |
| ML engineering | 360 | $200k | $250k | $287k |
| AI engineering | 326 | $186k | $229k | $277k |
| Data science | 207 | $166k | $219k | $260k |
| Data engineering | 138 | $166k | $210k | $268k |
| Analytics engineering | 37 | $143k | $195k | $215k |
| All other roles | 15,557 | $132k | $182k | $237k |
| Data analysis | 72 | $139k | $175k | $201k |

## Who is hiring (data & AI)
| Company | Open data & AI roles | Median pay |
|---|---|---|
| OpenAI | 152 | $366k |
| Anthropic | 117 | $362k |
| Waymo | 84 | $238k |
| SpaceX | 61 | $182k |
| Pinterest | 44 | $271k |
| Databricks | 43 | $222k |
| Reddit | 40 | $276k |
| Airwallex | 39 | $236k |
| DoorDash | 37 | $202k |
| Roblox | 36 | $285k |

## Skills that travel together (lift = how much more often than chance)
- NumPy + pandas: 38 postings, lift 20.3x
- Power BI + Tableau: 29 postings, lift 19.3x
- MySQL + PostgreSQL: 20 postings, lift 17.1x
- CUDA/GPU programming + vLLM/TensorRT serving: 26 postings, lift 16.0x
- NumPy + scikit-learn: 29 postings, lift 13.7x
- pandas + scikit-learn: 36 postings, lift 13.1x
- Looker + Power BI: 20 postings, lift 12.6x
- Looker + Tableau: 56 postings, lift 12.3x

## LinkedIn post draft
```text
I track 28,816 open tech jobs from 265 companies with a pipeline I built (free, rebuilt daily).
This week, across 1,980 data & AI roles:
• The most requested skills: Python (65%), Machine learning (62%), LLMs (41%).
• Highest-paid family: Research science (median $300k); data engineering median: $210k.
• NumPy and pandas show up together 20.3x more often than chance.
Method + code: <repo link>. Sample = companies on Greenhouse/Lever/Ashby, so it skews to tech scale-ups.
```

## Method & caveats
- Sources: public Greenhouse/Lever/Ashby job-board APIs + HN 'Who is hiring'. ~270 companies; skews to US tech scale-ups and AI labs (enterprises on Workday/Taleo are not covered).
- Skills: curated taxonomy (156 skills, regex + context rules, vendor self-mentions removed).
- Pay: ATS structured pay ranges first, else text-parsed ranges (98.8% precision vs ATS ground truth); annualised, converted with ECB FX rates; groups under 5 postings suppressed.
