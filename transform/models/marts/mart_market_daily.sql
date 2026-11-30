-- Daily market pulse per role family: open stock, inflow (new) and outflow (closed).
with obs_days as (
    select distinct o.observed_date, o.posting_key
    from {{ ref('stg_lake__observations') }} as o
),

f as (
    select posting_key, role_family, is_data_ai, is_duplicate,
           cast(first_seen_at as date) as first_seen_date,
           cast(closed_detected_at as date) as closed_date
    from {{ ref('fct_postings') }}
),

open_stock as (
    select d.observed_date as day, f.role_family, f.is_data_ai, count(*) as open_postings
    from obs_days as d
    inner join f on f.posting_key = d.posting_key
    where not f.is_duplicate
    group by all
),

inflow as (
    select first_seen_date as day, role_family, is_data_ai, count(*) as new_postings
    from f where not is_duplicate group by all
),

outflow as (
    select closed_date as day, role_family, is_data_ai, count(*) as closed_postings
    from f where closed_date is not null and not is_duplicate group by all
)

select
    s.day,
    s.role_family,
    s.is_data_ai,
    s.open_postings,
    coalesce(i.new_postings, 0)     as new_postings,
    coalesce(o.closed_postings, 0)  as closed_postings
from open_stock as s
left join inflow as i using (day, role_family, is_data_ai)
left join outflow as o using (day, role_family, is_data_ai)
