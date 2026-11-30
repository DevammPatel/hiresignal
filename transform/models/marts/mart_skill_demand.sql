-- Which skills are in demand, per data/AI role family (plus an all-families rollup), and what
-- they pay: median salary of postings requiring the skill vs. same-family postings that don't.
with base as (
    select posting_key, role_family, salary_mid_usd, skills
    from {{ ref('fct_postings') }}
    where is_open and not is_duplicate and is_data_ai
),

families as (
    select role_family, posting_key, salary_mid_usd, skills from base
    union all
    select 'all_data_ai', posting_key, salary_mid_usd, skills from base
),

family_size as (
    select role_family, count(*) as n_family_postings from families group by role_family
),

skills_in_family as (
    select distinct f.role_family, unnest(f.skills) as skill_id from families as f
),

-- every (family, skill, posting) with a has_skill flag -> with/without medians in one pass
grid as (
    select
        sf.role_family,
        sf.skill_id,
        f.posting_key,
        f.salary_mid_usd,
        list_contains(f.skills, sf.skill_id) as has_skill
    from skills_in_family as sf
    inner join families as f on f.role_family = sf.role_family
),

agg as (
    select
        role_family,
        skill_id,
        count(*) filter (where has_skill)                                     as n_postings,
        count(salary_mid_usd) filter (where has_skill)                        as n_with_salary,
        median(salary_mid_usd) filter (where has_skill)                       as median_salary_with,
        median(salary_mid_usd) filter (where not has_skill)                   as median_salary_without
    from grid
    group by role_family, skill_id
)

select
    a.role_family,
    a.skill_id,
    s.skill_name,
    s.category,
    a.n_postings,
    fs.n_family_postings,
    round(a.n_postings / fs.n_family_postings, 4)                             as share_of_postings,
    rank() over (partition by a.role_family order by a.n_postings desc)       as demand_rank,
    a.n_with_salary,
    case when a.n_with_salary >= {{ var('min_group_size') }} then a.median_salary_with end    as median_salary_with,
    case when a.n_with_salary >= {{ var('min_group_size') }} then a.median_salary_without end as median_salary_without,
    case when a.n_with_salary >= {{ var('min_group_size') }}
         then round(a.median_salary_with / nullif(a.median_salary_without, 0) - 1, 4) end    as salary_premium_pct
from agg as a
inner join family_size as fs on fs.role_family = a.role_family
inner join {{ ref('dim_skills') }} as s on s.skill_id = a.skill_id
