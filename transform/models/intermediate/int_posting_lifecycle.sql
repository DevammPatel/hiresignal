-- When was each posting first/last seen, is it still open, and when did it close?
--
-- Closure is only inferred from a *successful* fetch of the posting's board that no longer lists
-- it. A failed fetch (timeout, 5xx) therefore never fakes hundreds of closures.
with obs as (
    select * from {{ ref('stg_lake__observations') }}
),

board_ok_runs as (
    select source, slug, fetched_at as run_at
    from {{ ref('stg_lake__fetch_log') }}
    where is_ok
),

latest_board_run as (
    select source, slug, max(run_at) as latest_ok_run_at
    from board_ok_runs
    group by source, slug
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

closures as (
    select p.posting_key, min(b.run_at) as closed_detected_at
    from postings as p
    inner join board_ok_runs as b
        on b.source = p.source and b.slug = p.slug and b.run_at > p.last_seen_at
    group by p.posting_key
)

select
    p.*,
    l.latest_ok_run_at,
    p.last_seen_at >= l.latest_ok_run_at      as is_open,
    c.closed_detected_at
from postings as p
left join latest_board_run as l on l.source = p.source and l.slug = p.slug
left join closures as c on c.posting_key = p.posting_key
