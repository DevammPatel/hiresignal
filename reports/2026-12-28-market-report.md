# Data & AI job market report — December 28, 2026

**28,215 open postings** from **260 companies**, of which **1,911 are data & AI roles**. Median disclosed data & AI pay: **$237k** (69% of postings disclose pay). Remote share: 18%.

![skills](assets/2026-12-28-skills.png)

## This week
- **66 data & AI roles appeared** and **74 were taken down**.
- A typical data & AI posting stays up **62 days**. Quickest to slowest: data engineering (37), data analysis (47), AI engineering (57), ML engineering (65), data science (82), research science (87).

## Skills in demand (all data & AI roles)
| Skill | Share of postings | Postings |
|---|---|---|
| Python | 66% | 1,258 |
| Machine learning | 63% | 1,197 |
| LLMs | 40% | 762 |
| AI agents | 36% | 692 |
| SQL | 32% | 604 |
| Statistics | 23% | 441 |
| ETL/ELT pipelines | 19% | 359 |
| PyTorch | 17% | 327 |
| LLM evaluation | 15% | 293 |
| AWS | 15% | 279 |
| Reinforcement learning | 14% | 264 |
| Deep learning | 14% | 262 |

## Top 3 skills by role family
- **AI engineering**: AI agents (61%), Python (61%), LLMs (60%)
- **Analytics engineering**: SQL (98%), Python (82%), dbt (71%)
- **Data analysis**: SQL (81%), Dashboards & data visualization (63%), Python (54%)
- **Data engineering**: Python (66%), ETL/ELT pipelines (59%), SQL (55%)
- **Data science**: Python (84%), SQL (70%), Machine learning (69%)
- **ML engineering**: Machine learning (100%), Python (69%), PyTorch (42%)
- **Research science**: Machine learning (75%), LLMs (56%), Python (52%)

![salaries](assets/2026-12-28-salaries.png)

## Pay by role family (annual USD, postings that disclose pay)
| Role family | Postings | 25th pct | Median | 75th pct |
|---|---|---|---|---|
| Research science | 206 | $224k | $307k | $440k |
| ML engineering | 336 | $200k | $250k | $286k |
| AI engineering | 321 | $195k | $230k | $278k |
| Data science | 213 | $179k | $221k | $258k |
| Data engineering | 123 | $173k | $215k | $270k |
| Analytics engineering | 37 | $152k | $195k | $220k |
| All other roles | 15,169 | $132k | $184k | $238k |
| Data analysis | 75 | $131k | $173k | $206k |

## Who is hiring (data & AI)
| Company | Open data & AI roles | Median pay |
|---|---|---|
| OpenAI | 169 | $348k |
| Anthropic | 125 | $362k |
| Waymo | 75 | $238k |
| SpaceX | 50 | $182k |
| Airwallex | 41 | $236k |
| Reddit | 39 | $276k |
| Roblox | 36 | $299k |
| Zoox | 36 | $267k |
| Databricks | 35 | $222k |
| DoorDash | 35 | $192k |

## Skills that travel together (lift = how much more often than chance)
- NumPy + pandas: 34 postings, lift 21.1x
- NumPy + scikit-learn: 28 postings, lift 16.4x
- CUDA/GPU programming + vLLM/TensorRT serving: 27 postings, lift 16.2x
- pandas + scikit-learn: 38 postings, lift 14.2x
- Apache Flink + Apache Kafka: 55 postings, lift 13.9x
- Claude/Anthropic API + OpenAI API/GPT: 20 postings, lift 13.7x
- XGBoost/LightGBM + scikit-learn: 21 postings, lift 13.5x
- Hugging Face + LangChain/LangGraph: 24 postings, lift 13.1x

## LinkedIn post draft
```text
I track 28,215 open tech jobs from 260 companies with a pipeline I built (free, rebuilt daily).
This week, across 1,911 data & AI roles:
• The most requested skills: Python (66%), Machine learning (63%), LLMs (40%).
• Highest-paid family: Research science (median $307k); data engineering median: $215k.
• NumPy and pandas show up together 21.1x more often than chance.
Method + code: https://github.com/DevammPatel/hiresignal. Sample = companies on Greenhouse/Lever/Ashby, so it skews to tech scale-ups.
```

## Method & caveats
- Sources: public Greenhouse/Lever/Ashby job-board APIs + HN 'Who is hiring'. 260 companies; skews to US tech scale-ups and AI labs (enterprises on Workday/Taleo are not covered).
- Skills: curated taxonomy (156 skills, regex + context rules, vendor self-mentions removed).
- Pay: ATS structured pay ranges first, else text-parsed ranges (99.1% precision vs ATS ground truth); annualised, converted with ECB FX rates; groups under 5 postings suppressed.
