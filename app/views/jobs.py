import streamlit as st
from hs_ui import DATA_FAMILIES, SENIORITY, caveat, fam, q

st.title("Latest roles")
st.caption("Every open data & AI posting we track, newest first. Links go to the company's own page.")

c1, c2, c3, c4 = st.columns([3, 2, 2, 2])
text = c1.text_input("Search", placeholder="Title, company or skill")
picked = st.session_state.get("family")  # chosen on the home page
fams = c2.multiselect("Role family", DATA_FAMILIES, default=[picked] if picked in DATA_FAMILIES else [], format_func=fam, placeholder="All")
levels = c3.multiselect("Seniority", SENIORITY, placeholder="Any")
regions = q("""select region from marts.fct_postings where is_open and is_data_ai and region is not null
               group by 1 order by count(*) desc""").region.tolist()
region = c4.multiselect("Region", regions, placeholder="Anywhere")
c1, c2, c3 = st.columns([3, 2, 4], vertical_alignment="bottom")
days = c1.segmented_control("Published in the last", [1, 3, 7, 30, 0], default=7,
                            format_func=lambda n: "Any time" if n == 0 else f"{n} day{'s' if n > 1 else ''}")
min_pay = c2.number_input("Pay at least ($k)", 0, 1000, 0, step=10)
remote = c3.toggle("Remote only")

LIMIT = 500
jobs = q(f"""
    with latest as (select max(last_seen_at) as at from marts.fct_postings)
    select coalesce(f.published_at, f.first_seen_at) as published, f.title, f.company_name, f.role_family, f.seniority,
           coalesce(f.metro, f.location_raw) as location, f.is_remote,
           coalesce(f.salary_min_usd, case when p.p50 is not null then p.p10 end) as pay_from,
           coalesce(f.salary_max_usd, case when p.p50 is not null then p.p90 end) as pay_to,
           case when f.salary_mid_usd is not null then 'Posted' when p.p50 is not null then 'Estimated' end as pay_source,
           list_transform(f.skills, lambda x: coalesce(m.names[x], x)) as skills, f.url,
           count(*) over () as n_total
    from marts.fct_postings f cross join latest
    cross join (select map(list(skill_id), list(skill_name)) as names from marts.dim_skills) m
    left join ml.salary_predictions p on p.posting_key = f.posting_key
    where f.is_open and not f.is_duplicate and f.is_data_ai
      and (? = 0 or coalesce(f.published_at, f.first_seen_at) >= latest.at - to_days(?::int))
      and (len(?::varchar[]) = 0 or list_contains(?::varchar[], f.role_family))
      and (len(?::varchar[]) = 0 or list_contains(?::varchar[], f.seniority))
      and (len(?::varchar[]) = 0 or list_contains(?::varchar[], f.region))
      and (not ? or f.is_remote)
      and (? = 0 or coalesce(f.salary_max_usd, p.p50) >= ? * 1000)
      and (? = '' or contains(lower(concat_ws(' ', f.title, f.company_name, array_to_string(f.skills, ' '))), lower(?)))
    order by published desc, f.title limit {LIMIT}""",
         (days or 0, days or 0, tuple(fams), tuple(fams), tuple(levels), tuple(levels), tuple(region), tuple(region),
          remote, min_pay, min_pay, text.strip(), text.strip()))

if jobs.empty:
    st.info("Nothing matches. Try a longer period or fewer filters.")
else:
    n = int(jobs.n_total.iloc[0])
    st.markdown(f"**{n:,} roles**" + (f", showing the newest {LIMIT}" if n > LIMIT else ""))
    jobs["role_family"] = jobs.role_family.map(fam)
    st.dataframe(jobs.drop(columns=["n_total", "is_remote"]), hide_index=True, height=560, column_config={
        "published": st.column_config.DateColumn("Published", format="MMM D"),
        "title": st.column_config.TextColumn("Role", width="large"), "company_name": "Company", "role_family": "Family",
        "seniority": "Level", "location": "Location",
        "pay_from": st.column_config.NumberColumn("Pay from", format="$%,.0f"),
        "pay_to": st.column_config.NumberColumn("Pay to", format="$%,.0f"),
        "pay_source": st.column_config.TextColumn("Pay is", help="Posted by the employer, or our model's 80% range"),
        "skills": st.column_config.ListColumn("Skills"),
        "url": st.column_config.LinkColumn("Apply", display_text="open ↗")})
caveat()
