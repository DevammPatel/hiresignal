-- Company dimension (one row per company_key, across ATS boards).
with seed as (
    select
        company_key,
        any_value(company)                         as company_name,
        list(distinct ats order by ats)            as ats_boards,
        min(discovered_on)                         as discovered_on
    from {{ ref('companies') }}
    where enabled
    group by company_key
),

stats as (
    select
        company_key,
        count(*) filter (where is_open and not is_duplicate)                       as n_open_postings,
        count(*) filter (where is_open and not is_duplicate and is_data_ai)        as n_open_data_ai,
        min(first_seen_at)                                                         as first_seen_at
    from {{ ref('fct_postings') }}
    group by company_key
)

select
    s.company_key,
    s.company_name,
    s.ats_boards,
    s.discovered_on,
    coalesce(st.n_open_postings, 0)  as n_open_postings,
    coalesce(st.n_open_data_ai, 0)   as n_open_data_ai,
    st.first_seen_at
from seed as s
left join stats as st on st.company_key = s.company_key
union all
select 'hackernews', 'Hacker News: Who is hiring?', ['hackernews'], null,
       coalesce(n_open_postings, 0), coalesce(n_open_data_ai, 0), first_seen_at
from stats where company_key = 'hackernews'
