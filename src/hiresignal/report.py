"""Weekly market report: Markdown + PNG charts + a LinkedIn-ready post draft, generated from the marts.

The report is the project's content engine: every number in it is reproducible from the warehouse.
"""

from __future__ import annotations

import json
from datetime import date

import duckdb
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from hiresignal import config  # noqa: E402
from hiresignal.enrich.skills import load_taxonomy  # noqa: E402

REPO_URL = "https://github.com/DevammPatel/hiresignal"
BLUE, BLUE_LIGHT, BLUE_PALE = "#2a78d6", "#86b6ef", "#b7d3f6"
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#898781", "#e1e0d9", "#fcfcfb"
FAM = {"data_engineering": "Data engineering", "analytics_engineering": "Analytics engineering",
       "data_science": "Data science", "data_analysis": "Data analysis", "ml_engineering": "ML engineering",
       "ai_engineering": "AI engineering", "research_science": "Research science",
       "other_tech_and_business": "All other roles"}


def _mid(family: str) -> str:
    """Family name for the middle of a sentence: "data science", but "ML engineering"."""
    name = FAM.get(family, family)
    return name if name[:2].isupper() else name[0].lower() + name[1:]


def _style(ax, title: str) -> None:
    ax.set_facecolor(SURFACE)
    ax.figure.set_facecolor(SURFACE)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(axis="x", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_title(title, loc="left", color=INK, fontsize=12, fontweight="bold")
    for lbl in ax.get_yticklabels():
        lbl.set_color(INK)


def _chart_skills(df, path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.2), dpi=160)
    d = df.iloc[::-1]
    ax.barh(d.skill_name, d.share_of_postings * 100, color=BLUE, height=0.6)
    ax.set_xlabel("% of open data & AI postings", color=MUTED, fontsize=9)
    _style(ax, "Most requested skills in data & AI postings")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def _chart_salaries(df, path) -> None:
    fig, ax = plt.subplots(figsize=(7, 4.0), dpi=160)
    d = df.sort_values("p50_usd")
    y = range(len(d))
    ax.hlines(y, d.p10_usd / 1000, d.p90_usd / 1000, color=BLUE_PALE, linewidth=2)
    ax.hlines(y, d.p25_usd / 1000, d.p75_usd / 1000, color=BLUE_LIGHT, linewidth=9, capstyle="round")
    ax.scatter(d.p50_usd / 1000, y, color=BLUE, s=55, zorder=3, edgecolor="white", linewidth=1.5)
    ax.set_yticks(list(y), [FAM.get(f, f) for f in d.role_family])
    ax.set_xlabel("Annual salary, $k (line 10th-90th pct, band IQR, dot median)", color=MUTED, fontsize=9)
    _style(ax, "What data & AI roles pay")
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def write_report(today: date | None = None) -> str:
    today = today or date.today()
    con = duckdb.connect(str(config.WAREHOUSE_PATH), read_only=True)
    q = lambda s: con.execute(s).df()  # noqa: E731
    k = q("""select count(*) n_open, count(distinct company_key) n_co, count(*) filter (where is_data_ai) n_da,
                    median(salary_mid_usd) filter (where is_data_ai) med,
                    avg((salary_mid_usd is not null)::int) filter (where is_data_ai) sal_cov,
                    avg(is_remote::int) filter (where is_data_ai) remote
             from marts.fct_postings where is_open and not is_duplicate""").iloc[0]
    skills = q("""select skill_name, share_of_postings, n_postings from marts.mart_skill_demand
                  where role_family = 'all_data_ai' order by demand_rank, skill_name limit 12""")
    sal = q("""select * from marts.mart_salary_bands where seniority='all' and region='all'
               and role_family not in ('all') order by p50_usd desc""")
    comp = q("""select company_name, n_open_data_ai, median_salary_data_ai from marts.mart_company_hiring
                order by n_open_data_ai desc, company_name limit 10""")
    pairs = q("""select a.skill_name as a, b.skill_name as b, c.n_both, c.lift
                 from marts.mart_skill_cooccurrence c
                 join marts.dim_skills a on a.skill_id = c.skill_a join marts.dim_skills b on b.skill_id = c.skill_b
                 where c.n_both >= 20 order by c.lift desc limit 8""")
    fam_top = q("""select role_family, skill_name, share_of_postings from marts.mart_skill_demand
                   where role_family != 'all_data_ai' and demand_rank <= 3 order by role_family, demand_rank, skill_name""")
    week = q("""with d as (select day, sum(new_postings) n, sum(closed_postings) c
                          from marts.mart_market_daily where is_data_ai group by day), m as (select max(day) t from d)
                select sum(n)::int as new, sum(c)::int as closed, count(*) as runs from d, m where day > m.t - 7 and day > (select min(day) from d)""").iloc[0]
    ttc = q("""select distinct role_family, median_days_to_close as days, n_closed from ml.survival_curves
               where median_days_to_close is not null order by days, role_family""")
    con.close()
    precision = json.loads((config.REPORTS_DIR / "evals" / "salary_parser.json").read_text())["precision"]

    assets = config.REPORTS_DIR / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    _chart_skills(skills, assets / f"{today}-skills.png")
    _chart_salaries(sal[sal.role_family != "other_tech_and_business"], assets / f"{today}-salaries.png")

    top3 = ", ".join(f"{r.skill_name} ({r.share_of_postings:.0%})" for r in skills.head(3).itertuples())
    hi = sal[sal.role_family != "other_tech_and_business"].iloc[0]
    de = sal[sal.role_family == "data_engineering"]
    overall, by_family = ttc[ttc.role_family == "all_data_ai"], ttc[ttc.role_family != "all_data_ai"]
    pair = pairs.iloc[0] if len(pairs) else None
    lines = [
        f"# Data & AI job market report — {today:%B %d, %Y}",
        "",
        f"**{int(k.n_open):,} open postings** from **{int(k.n_co)} companies**, of which **{int(k.n_da):,} are data & AI "
        f"roles**. Median disclosed data & AI pay: **${k.med / 1000:,.0f}k** ({k.sal_cov:.0%} of postings disclose pay). "
        f"Remote share: {k.remote:.0%}.",
        "",
        f"![skills](assets/{today}-skills.png)",
        "",
        *([] if not week.runs else [
            "## This week",
            f"- **{week.new:,} data & AI roles appeared** and **{week.closed:,} were taken down**.",
            *([f"- A typical data & AI posting stays up **{overall.days.iloc[0]:.0f} days**. "
               + "Quickest to slowest: " + ", ".join(f"{_mid(r.role_family)} ({r.days:.0f})" for r in by_family.itertuples()) + "."]
              if len(overall) and len(by_family) else []),
            ""]),
        "## Skills in demand (all data & AI roles)",
        "| Skill | Share of postings | Postings |", "|---|---|---|",
        *[f"| {r.skill_name} | {r.share_of_postings:.0%} | {r.n_postings:,} |" for r in skills.itertuples()],
        "",
        "## Top 3 skills by role family",
        *[f"- **{FAM.get(f, f)}**: " + ", ".join(f"{r.skill_name} ({r.share_of_postings:.0%})" for r in g.itertuples())
          for f, g in fam_top.groupby("role_family")],
        "",
        f"![salaries](assets/{today}-salaries.png)",
        "",
        "## Pay by role family (annual USD, postings that disclose pay)",
        "| Role family | Postings | 25th pct | Median | 75th pct |", "|---|---|---|---|---|",
        *[f"| {FAM.get(r.role_family, r.role_family)} | {r.n_postings:,} | ${r.p25_usd / 1000:,.0f}k | "
          f"${r.p50_usd / 1000:,.0f}k | ${r.p75_usd / 1000:,.0f}k |" for r in sal.itertuples()],
        "",
        "## Who is hiring (data & AI)",
        "| Company | Open data & AI roles | Median pay |", "|---|---|---|",
        *[f"| {r.company_name} | {r.n_open_data_ai} | "
          f"{'—' if r.median_salary_data_ai != r.median_salary_data_ai else f'${r.median_salary_data_ai / 1000:,.0f}k'} |"
          for r in comp.itertuples()],
        "",
        "## Skills that travel together (lift = how much more often than chance)",
        *[f"- {r.a} + {r.b}: {r.n_both} postings, lift {r.lift:.1f}x" for r in pairs.itertuples()],
        "",
        "## LinkedIn post draft",
        "```text",
        f"I track {int(k.n_open):,} open tech jobs from {int(k.n_co)} companies with a pipeline I built (free, rebuilt daily).",
        f"This week, across {int(k.n_da):,} data & AI roles:",
        f"• The most requested skills: {top3}.",
        f"• Highest-paid family: {FAM.get(hi.role_family)} (median ${hi.p50_usd / 1000:,.0f}k)"
        + (f"; data engineering median: ${de.iloc[0].p50_usd / 1000:,.0f}k." if len(de) else "."),
        (f"• {pair.a} and {pair.b} show up together {pair.lift:.1f}x more often than chance." if pair is not None else ""),
        f"Method + code: {REPO_URL}. Sample = companies on Greenhouse/Lever/Ashby, so it skews to tech scale-ups.",
        "```",
        "",
        "## Method & caveats",
        f"- Sources: public Greenhouse/Lever/Ashby job-board APIs + HN 'Who is hiring'. {int(k.n_co)} companies; skews to "
        "US tech scale-ups and AI labs (enterprises on Workday/Taleo are not covered).",
        f"- Skills: curated taxonomy ({len(load_taxonomy())} skills, regex + context rules, "
        "vendor self-mentions removed).",
        f"- Pay: ATS structured pay ranges first, else text-parsed ranges ({precision:.1%} precision vs ATS ground truth); "
        "annualised, converted with ECB FX rates; groups under 5 postings suppressed.",
    ]
    out = config.REPORTS_DIR / f"{today}-market-report.md"
    out.write_text("\n".join(lines) + "\n")
    print(f"report: {out}")
    return str(out)
