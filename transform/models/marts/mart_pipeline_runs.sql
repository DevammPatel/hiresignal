-- Operational health of every pipeline run (feeds the "Pipeline health" page).
select
    run_id,
    min(fetched_at)                                          as run_at,
    count(*)                                                 as boards_attempted,
    count(*) filter (where is_ok)                            as boards_ok,
    round(count(*) filter (where is_ok) / count(*), 4)       as board_success_rate,
    sum(n_jobs)                                              as postings_observed,
    sum(n_new_payloads)                                      as new_or_changed_payloads,
    round(sum(n_new_payloads) / nullif(sum(n_jobs), 0), 4)   as change_rate,
    quantile_cont(duration_ms, 0.5)                          as p50_fetch_ms,
    quantile_cont(duration_ms, 0.95)                         as p95_fetch_ms,
    list(source || '/' || slug) filter (where not is_ok)     as failed_boards
from {{ ref('stg_lake__fetch_log') }}
group by run_id
