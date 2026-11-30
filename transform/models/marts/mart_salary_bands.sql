-- Salary percentiles by role family x seniority x region (with rollups), USD annualised midpoints.
-- Groups smaller than min_group_size are suppressed: small-n percentiles are noise, not insight.
with base as (
    select
        case when is_data_ai then role_family else 'other_tech_and_business' end as role_family,
        seniority,
        coalesce(region, 'Unknown') as region,
        salary_mid_usd
    from {{ ref('fct_postings') }}
    where is_open and not is_duplicate and salary_mid_usd is not null
),

grouped as (
    select
        coalesce(role_family, 'all') as role_family,
        coalesce(seniority, 'all')   as seniority,
        coalesce(region, 'all')      as region,
        count(*)                                       as n_postings,
        quantile_cont(salary_mid_usd, 0.10)            as p10,
        quantile_cont(salary_mid_usd, 0.25)            as p25,
        quantile_cont(salary_mid_usd, 0.50)            as p50,
        quantile_cont(salary_mid_usd, 0.75)            as p75,
        quantile_cont(salary_mid_usd, 0.90)            as p90
    from base
    group by grouping sets (
        (role_family, seniority, region), (role_family, seniority), (role_family, region),
        (role_family), (seniority), ()
    )
)

select
    cast(role_family as varchar)  as role_family,
    cast(seniority as varchar)    as seniority,
    cast(region as varchar)       as region,
    cast(n_postings as integer)   as n_postings,
    round(p10)::double as p10_usd,
    round(p25)::double as p25_usd,
    round(p50)::double as p50_usd,
    round(p75)::double as p75_usd,
    round(p90)::double as p90_usd
from grouped
where n_postings >= {{ var('min_group_size') }}
