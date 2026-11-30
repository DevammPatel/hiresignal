-- One salary per posting version: structured ATS pay range first, text-parsed range as fallback.
-- Annualised in local currency, converted to USD with ECB rates, then sanity-bounded.
with e as (
    select * from {{ ref('stg_silver__postings_enriched') }}
),

picked as (
    select
        content_hash,
        case
            when ats_salary_max is not null then 'ats'
            when text_salary_max is not null then 'text'
        end                                                          as salary_source,
        coalesce(ats_salary_min, ats_salary_max, text_salary_min)   as amount_min,
        coalesce(ats_salary_max, text_salary_max)                    as amount_max,
        upper(coalesce(ats_salary_currency, text_salary_currency))   as currency,
        coalesce(ats_salary_period, text_salary_period, 'year')      as period
    from e
    where coalesce(ats_salary_max, text_salary_max) is not null
),

annualised as (
    select
        *,
        case period
            when 'hour' then 2080 when 'day' then 260 when 'week' then 52 when 'month' then 12 else 1
        end as annual_factor
    from picked
),

converted as (
    select
        a.*,
        fx.usd_per_unit,
        a.amount_min * a.annual_factor * fx.usd_per_unit as min_usd,
        a.amount_max * a.annual_factor * fx.usd_per_unit as max_usd
    from annualised as a
    left join {{ ref('stg_lake__fx_rates') }} as fx on fx.currency = a.currency
)

select
    content_hash,
    salary_source,
    currency            as salary_currency,
    period              as salary_period,
    amount_min          as salary_min_local,
    amount_max          as salary_max_local,
    round(min_usd)      as salary_min_usd,
    round(max_usd)      as salary_max_usd,
    round((min_usd + max_usd) / 2) as salary_mid_usd,
    case
        when usd_per_unit is null then 'unknown_currency'
        when (min_usd + max_usd) / 2 < {{ var('salary_min_usd') }} then 'below_floor'
        when (min_usd + max_usd) / 2 > {{ var('salary_max_usd') }} then 'above_ceiling'
    end                 as salary_rejected_reason
from converted
