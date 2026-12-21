# Data & AI job market report — December 21, 2026

**28,435 open postings** from **262 companies**, of which **1,912 are data & AI roles**. Median disclosed data & AI pay: **$237k** (69% of postings disclose pay). Remote share: 18%.

![skills](assets/2026-12-21-skills.png)

## Skills in demand (all data & AI roles)
| Skill | Share of postings | Postings |
|---|---|---|
| Python | 66% | 1,257 |
| Machine learning | 62% | 1,193 |
| LLMs | 40% | 764 |
| AI agents | 35% | 675 |
| SQL | 32% | 604 |
| Statistics | 23% | 439 |
| ETL/ELT pipelines | 19% | 358 |
| PyTorch | 17% | 331 |
| LLM evaluation | 15% | 295 |
| AWS | 15% | 294 |
| Reinforcement learning | 14% | 264 |
| Deep learning | 14% | 261 |

## Top 3 skills by role family
- **AI engineering**: AI agents (60%), Python (60%), LLMs (60%)
- **Analytics engineering**: SQL (96%), Python (81%), dbt (72%)
- **Data analysis**: SQL (82%), Dashboards & data visualization (66%), Python (55%)
- **Data engineering**: Python (66%), ETL/ELT pipelines (58%), SQL (54%)
- **Data science**: Python (84%), Machine learning (69%), SQL (69%)
- **ML engineering**: Machine learning (100%), Python (68%), PyTorch (43%)
- **Research science**: Machine learning (74%), LLMs (56%), Python (52%)

![salaries](assets/2026-12-21-salaries.png)

## Pay by role family (annual USD, postings that disclose pay)
| Role family | Postings | 25th pct | Median | 75th pct |
|---|---|---|---|---|
| Research science | 208 | $225k | $303k | $440k |
| ML engineering | 329 | $203k | $251k | $290k |
| AI engineering | 315 | $195k | $230k | $278k |
| Data science | 216 | $180k | $221k | $258k |
| Data engineering | 130 | $178k | $216k | $270k |
| Analytics engineering | 42 | $146k | $195k | $219k |
| All other roles | 15,260 | $132k | $184k | $238k |
| Data analysis | 73 | $129k | $175k | $207k |

## Who is hiring (data & AI)
| Company | Open data & AI roles | Median pay |
|---|---|---|
| OpenAI | 168 | $348k |
| Anthropic | 121 | $362k |
| Waymo | 77 | $238k |
| SpaceX | 48 | $190k |
| Airwallex | 41 | $236k |
| Reddit | 39 | $276k |
| Databricks | 37 | $222k |
| Roblox | 37 | $299k |
| Pinterest | 36 | $271k |
| Zoox | 36 | $267k |

## Skills that travel together (lift = how much more often than chance)
- NumPy + pandas: 35 postings, lift 20.1x
- CUDA/GPU programming + vLLM/TensorRT serving: 25 postings, lift 16.1x
- NumPy + scikit-learn: 29 postings, lift 16.0x
- XGBoost/LightGBM + MLflow: 21 postings, lift 14.3x
- pandas + scikit-learn: 41 postings, lift 13.9x
- Hugging Face + LangChain/LangGraph: 25 postings, lift 13.4x
- Apache Flink + Apache Kafka: 58 postings, lift 13.3x
- Claude/Anthropic API + OpenAI API/GPT: 22 postings, lift 12.9x

## LinkedIn post draft
```text
I track 28,435 open tech jobs from 262 companies with a pipeline I built (free, rebuilt daily).
This week, across 1,912 data & AI roles:
• The most requested skills: Python (66%), Machine learning (62%), LLMs (40%).
• Highest-paid family: Research science (median $303k); data engineering median: $216k.
• NumPy and pandas show up together 20.1x more often than chance.
Method + code: <repo link>. Sample = companies on Greenhouse/Lever/Ashby, so it skews to tech scale-ups.
```

## Method & caveats
- Sources: public Greenhouse/Lever/Ashby job-board APIs + HN 'Who is hiring'. ~270 companies; skews to US tech scale-ups and AI labs (enterprises on Workday/Taleo are not covered).
- Skills: curated taxonomy (156 skills, regex + context rules, vendor self-mentions removed).
- Pay: ATS structured pay ranges first, else text-parsed ranges (98.8% precision vs ATS ground truth); annualised, converted with ECB FX rates; groups under 5 postings suppressed.
