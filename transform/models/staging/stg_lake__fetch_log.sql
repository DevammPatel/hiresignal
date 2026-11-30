select
    run_id,
    fetched_at,
    source,
    slug,
    company_key,
    status,
    status = 'ok'          as is_ok,
    http_status,
    n_jobs,
    n_new_payloads,
    duration_ms,
    error
from {{ source('lake', 'fetch_log') }}
