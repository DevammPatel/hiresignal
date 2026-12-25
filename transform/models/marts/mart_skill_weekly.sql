-- How skill demand moves: share of open data & AI postings that ask for each skill, once per ISO week (its last run).
-- Skills come from each posting's current version, so a change here means the mix of open jobs changed.
with runs as (
    select date_trunc('week', observed_date) as week_start, max(observed_at) as snapshot_at
    from {{ ref('stg_lake__observations') }}
    group by 1
),

open_then as (
    select r.week_start, r.snapshot_at, f.posting_key, f.role_family, f.skills
    from runs as r
    inner join {{ ref('stg_lake__observations') }} as o on o.observed_at = r.snapshot_at
    inner join {{ ref('fct_postings') }} as f on f.posting_key = o.posting_key
    where f.is_data_ai and not f.is_duplicate
),

families as (
    select week_start, snapshot_at, posting_key, role_family, skills from open_then
    union all
    select week_start, snapshot_at, posting_key, 'all_data_ai', skills from open_then
),

family_size as (
    select week_start, role_family, count(*) as n_family_postings from families group by all
),

family_skills as (
    select week_start, snapshot_at, role_family, unnest(skills) as skill_id from families
),

counts as (
    select week_start, snapshot_at, role_family, skill_id, count(*) as n_postings
    from family_skills
    group by all
)

select
    cast(c.week_start as date)                              as week_start,
    c.snapshot_at,
    c.role_family,
    c.skill_id,
    s.skill_name,
    c.n_postings,
    fs.n_family_postings,
    round(c.n_postings / fs.n_family_postings, 4)           as share_of_postings
from counts as c
inner join family_size as fs on fs.week_start = c.week_start and fs.role_family = c.role_family
inner join {{ ref('dim_skills') }} as s on s.skill_id = c.skill_id
