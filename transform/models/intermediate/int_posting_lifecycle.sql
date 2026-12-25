-- When was each posting first/last seen, is it still open, and when did it close?
--
-- Closure is only inferred from a *successful* fetch of the posting's board that no longer lists
-- it. A failed fetch (timeout, 5xx) therefore never fakes hundreds of closures.
--
-- A 404 is different: it is a clear answer that the whole board is gone. After board_gone_after_runs of them in
-- a row the board's postings stop counting as open, with closed_reason = 'board_removed': the company moved or
-- took down its page, which says nothing about whether each job was filled.
with obs as (
    select * from {{ ref('stg_lake__observations') }}
),

fetches as (
    select source, slug, fetched_at as run_at, is_ok, status
    from {{ ref('stg_lake__fetch_log') }}
),

board_ok_runs as (
    select source, slug, run_at from fetches where is_ok
),

boards as (
    select source, slug, min(run_at) as first_ok_run_at, max(run_at) as latest_ok_run_at
    from board_ok_runs
    group by source, slug
),

removed_boards as (
    select b.source, b.slug, min(f.run_at) as removed_at
    from boards as b
    inner join fetches as f
        on f.source = b.source and f.slug = b.slug and f.run_at > b.latest_ok_run_at and f.status = 'not_found'
    group by b.source, b.slug
    having count(*) >= {{ var('board_gone_after_runs') }}
),

postings as (
    select
        posting_key,
        any_value(source)        as source,
        any_value(slug)          as slug,
        any_value(company_key)   as company_key,
        any_value(job_id)        as job_id,
        min(observed_at)         as first_seen_at,
        max(observed_at)         as last_seen_at,
        count(distinct run_id)   as n_runs_seen
    from obs
    group by posting_key
),

delistings as (
    select p.posting_key, min(b.run_at) as delisted_at
    from postings as p
    inner join board_ok_runs as b
        on b.source = p.source and b.slug = p.slug and b.run_at > p.last_seen_at
    group by p.posting_key
)

select
    p.*,
    b.latest_ok_run_at,
    -- False for postings already listed on our first look at the board: they appeared some time before that.
    p.first_seen_at > b.first_ok_run_at                         as is_first_seen_exact,
    p.last_seen_at >= b.latest_ok_run_at and r.removed_at is null as is_open,
    coalesce(d.delisted_at, r.removed_at)                       as closed_detected_at,
    case when d.delisted_at is not null then 'delisted'
         when r.removed_at is not null then 'board_removed' end as closed_reason
from postings as p
left join boards as b on b.source = p.source and b.slug = p.slug
left join delistings as d on d.posting_key = p.posting_key
left join removed_boards as r on r.source = p.source and r.slug = p.slug
