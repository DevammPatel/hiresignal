-- "Postings that ask for dbt also ask for...": pairwise co-occurrence with lift and Jaccard.
-- lift > 1 means the pair appears together more often than chance would predict.
with base as (
    select b.posting_key, b.skill_id
    from {{ ref('bridge_posting_skills') }} as b
    inner join {{ ref('fct_postings') }} as f on f.posting_key = b.posting_key
    where f.is_open and not f.is_duplicate and f.is_data_ai
),

n_total as (select count(distinct posting_key) as n from base),

singles as (select skill_id, count(*) as n_skill from base group by skill_id),

pairs as (
    select a.skill_id as skill_a, b.skill_id as skill_b, count(*) as n_both
    from base as a
    inner join base as b on a.posting_key = b.posting_key and a.skill_id < b.skill_id
    group by a.skill_id, b.skill_id
)

select
    p.skill_a,
    p.skill_b,
    p.n_both,
    sa.n_skill                                                          as n_a,
    sb.n_skill                                                          as n_b,
    round(p.n_both * t.n / (sa.n_skill * sb.n_skill), 3)                as lift,
    round(p.n_both / (sa.n_skill + sb.n_skill - p.n_both), 4)           as jaccard,
    round(p.n_both / sa.n_skill, 4)                                     as p_b_given_a,
    round(p.n_both / sb.n_skill, 4)                                     as p_a_given_b
from pairs as p
inner join singles as sa on sa.skill_id = p.skill_a
inner join singles as sb on sb.skill_id = p.skill_b
cross join n_total as t
where p.n_both >= 10
