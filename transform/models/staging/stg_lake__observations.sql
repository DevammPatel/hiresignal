select
    run_id,
    observed_at,
    cast(observed_at as date)                    as observed_date,
    source,
    slug,
    company_key,
    job_id,
    source || ':' || slug || ':' || job_id       as posting_key,
    content_hash
from {{ source('lake', 'observations') }}
