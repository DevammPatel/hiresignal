-- Who is hiring for data & AI, how much, and how (remote share, seniority mix, pay).
with open_postings as (
    select * from {{ ref('fct_postings') }}
    where is_open and not is_duplicate and source != 'hackernews'
),

fam as (
    select company_key, role_family, count(*) as n,
           row_number() over (partition by company_key order by count(*) desc, role_family) as rn
    from open_postings
    where is_data_ai
    group by company_key, role_family
)

select
    p.company_key,
    any_value(p.company_name)                                                           as company_name,
    count(*)                                                                            as n_open_postings,
    count(*) filter (where p.is_data_ai)                                                as n_open_data_ai,
    round(count(*) filter (where p.is_data_ai) / count(*), 4)                           as data_ai_share,
    count(*) filter (where p.is_data_ai and p.first_seen_at >= now() - interval 7 day)  as n_new_data_ai_7d,
    median(p.salary_mid_usd) filter (where p.is_data_ai)                                as median_salary_data_ai,
    round(avg(p.is_remote::int) filter (where p.is_data_ai), 4)                         as remote_share_data_ai,
    round(avg((p.seniority in ('senior', 'staff', 'principal'))::int)
          filter (where p.is_data_ai), 4)                                               as senior_plus_share_data_ai,
    any_value(f.role_family)                                                            as top_data_ai_family
from open_postings as p
left join fam as f on f.company_key = p.company_key and f.rn = 1
group by p.company_key
