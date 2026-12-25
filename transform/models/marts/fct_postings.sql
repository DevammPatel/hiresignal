-- The central fact table: one row per posting, current content + lifecycle + salary.
with lifecycle as (
    select * from {{ ref('int_posting_lifecycle') }}
),

current_version as (
    select posting_key, content_hash, version_number
    from {{ ref('int_posting_versions') }}
    where is_current_version
),

enriched as (
    select * from {{ ref('stg_silver__postings_enriched') }}
),

salaries as (
    select * from {{ ref('int_posting_salaries') }}
),

companies as (
    select company_key, any_value(company) as company_name
    from {{ ref('companies') }}
    group by company_key
),

joined as (
    select
        l.posting_key,
        l.source,
        l.company_key,
        case when l.source = 'hackernews' then coalesce(e.company_name_raw, 'Unknown (HN)')
             else coalesce(c.company_name, e.company_name_raw, l.company_key) end           as company_name,
        l.job_id,
        e.title,
        e.role_family,
        e.is_data_ai,
        e.seniority,
        e.department,
        e.team,
        e.employment_type,
        e.location_raw,
        e.country_code,
        e.metro,
        e.region,
        e.workplace_type,
        e.is_remote,
        e.published_at,
        l.first_seen_at,
        l.last_seen_at,
        l.is_open,
        l.closed_detected_at,
        l.closed_reason,
        l.is_first_seen_exact,
        date_diff('day', coalesce(e.published_at, l.first_seen_at),
                  coalesce(l.closed_detected_at, l.last_seen_at))                           as days_listed,
        e.years_experience_min,
        e.skills,
        e.n_skills,
        case when s.salary_rejected_reason is null then s.salary_source end                as salary_source,
        case when s.salary_rejected_reason is null then s.salary_currency end              as salary_currency,
        case when s.salary_rejected_reason is null then s.salary_period end                as salary_period,
        case when s.salary_rejected_reason is null then s.salary_min_usd end               as salary_min_usd,
        case when s.salary_rejected_reason is null then s.salary_max_usd end               as salary_max_usd,
        case when s.salary_rejected_reason is null then s.salary_mid_usd end               as salary_mid_usd,
        s.salary_rejected_reason,
        e.url,
        e.description_chars,
        e.is_listed,
        cv.version_number                                                                   as n_versions,
        cv.content_hash,
        e.extractor_version,
        lower(regexp_replace(e.title, '[^A-Za-z0-9]+', ' ', 'g'))                           as title_norm
    from lifecycle as l
    inner join current_version as cv on cv.posting_key = l.posting_key
    inner join enriched as e on e.content_hash = cv.content_hash
    left join salaries as s on s.content_hash = cv.content_hash
    left join companies as c on c.company_key = l.company_key
)

select
    * exclude (title_norm),
    -- Evergreen requisitions (e.g. a 2009 posting still open) break time-to-fill statistics;
    -- the days_listed test surfaced them, so they are flagged rather than silently mixed in.
    coalesce(days_listed > 365, false)                                                      as is_evergreen,
    -- Cross-board duplicates (same company on two ATSs, or the same req posted twice):
    -- keep the most recently published copy as canonical, flag the rest.
    row_number() over (
        partition by company_key, title_norm, coalesce(location_raw, ''), is_open
        order by published_at desc nulls last, posting_key
    ) > 1                                                                                   as is_duplicate
from joined
where is_listed
