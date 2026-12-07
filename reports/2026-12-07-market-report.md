# Data & AI job market report — December 07, 2026

**28,828 open postings** from **265 companies**, of which **1,978 are data & AI roles**. Median disclosed data & AI pay: **$236k** (67% of postings disclose pay). Remote share: 19%.

![skills](assets/2026-12-07-skills.png)

## Skills in demand (all data & AI roles)
| Skill | Share of postings | Postings |
|---|---|---|
| Python | 65% | 1,276 |
| Machine learning | 62% | 1,228 |
| LLMs | 40% | 798 |
| AI agents | 34% | 669 |
| SQL | 32% | 636 |
| Statistics | 23% | 460 |
| ETL/ELT pipelines | 19% | 381 |
| PyTorch | 17% | 340 |
| AWS | 15% | 305 |
| LLM evaluation | 14% | 284 |
| Dashboards & data visualization | 14% | 279 |
| Deep learning | 14% | 271 |

## Top 3 skills by role family
- **AI engineering**: LLMs (61%), Python (60%), AI agents (59%)
- **Analytics engineering**: SQL (96%), Python (77%), dbt (75%)
- **Data analysis**: SQL (81%), Dashboards & data visualization (68%), Reporting (53%)
- **Data engineering**: Python (68%), ETL/ELT pipelines (57%), SQL (57%)
- **Data science**: Python (85%), SQL (75%), Statistics (71%)
- **ML engineering**: Machine learning (100%), Python (66%), LLMs (42%)
- **Research science**: Machine learning (75%), LLMs (55%), Python (50%)

![salaries](assets/2026-12-07-salaries.png)

## Pay by role family (annual USD, postings that disclose pay)
| Role family | Postings | 25th pct | Median | 75th pct |
|---|---|---|---|---|
| Research science | 207 | $214k | $300k | $440k |
| ML engineering | 356 | $202k | $250k | $287k |
| AI engineering | 314 | $195k | $230k | $278k |
| Data science | 203 | $181k | $221k | $263k |
| Data engineering | 141 | $165k | $213k | $264k |
| Analytics engineering | 38 | $143k | $195k | $214k |
| All other roles | 15,525 | $132k | $183k | $237k |
| Data analysis | 76 | $140k | $176k | $202k |

## Who is hiring (data & AI)
| Company | Open data & AI roles | Median pay |
|---|---|---|
| OpenAI | 153 | $366k |
| Anthropic | 118 | $362k |
| Waymo | 80 | $238k |
| SpaceX | 62 | $170k |
| Databricks | 44 | $222k |
| Pinterest | 43 | $271k |
| Reddit | 39 | $276k |
| Airwallex | 38 | $241k |
| DoorDash | 37 | $202k |
| Roblox | 36 | $285k |

## Skills that travel together (lift = how much more often than chance)
- NumPy + pandas: 36 postings, lift 20.7x
- Power BI + Tableau: 25 postings, lift 20.5x
- MySQL + PostgreSQL: 20 postings, lift 16.5x
- CUDA/GPU programming + vLLM/TensorRT serving: 25 postings, lift 15.9x
- NumPy + scikit-learn: 28 postings, lift 15.0x
- pandas + scikit-learn: 34 postings, lift 13.4x
- Looker + Tableau: 52 postings, lift 12.9x
- Hugging Face + LangChain/LangGraph: 24 postings, lift 11.9x

## LinkedIn post draft
```text
I track 28,828 open tech jobs from 265 companies with a pipeline I built (free, rebuilt daily).
This week, across 1,978 data & AI roles:
• The most requested skills: Python (65%), Machine learning (62%), LLMs (40%).
• Highest-paid family: Research science (median $300k); data engineering median: $213k.
• NumPy and pandas show up together 20.7x more often than chance.
Method + code: <repo link>. Sample = companies on Greenhouse/Lever/Ashby, so it skews to tech scale-ups.
```

## Method & caveats
- Sources: public Greenhouse/Lever/Ashby job-board APIs + HN 'Who is hiring'. ~270 companies; skews to US tech scale-ups and AI labs (enterprises on Workday/Taleo are not covered).
- Skills: curated taxonomy (156 skills, regex + context rules, vendor self-mentions removed).
- Pay: ATS structured pay ranges first, else text-parsed ranges (98.8% precision vs ATS ground truth); annualised, converted with ECB FX rates; groups under 5 postings suppressed.
