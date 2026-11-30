-- SCD Type 2 history of every posting, derived from daily observations.
--
-- Gaps-and-islands rather than GROUP BY content_hash: if a posting goes A -> B -> A (edited, then
-- reverted) a naive group-by would merge both A periods into one overlapping interval.
with obs as (
    select posting_key, content_hash, observed_at, run_id
    from {{ ref('stg_lake__observations') }}
),

flagged as (
    select
        *,
        case
            when lag(content_hash) over (partition by posting_key order by observed_at) = content_hash then 0
            else 1
        end as is_new_version
    from obs
),

islands as (
    select
        *,
        sum(is_new_version) over (
            partition by posting_key order by observed_at rows between unbounded preceding and current row
        ) as version_number
    from flagged
),

versions as (
    select
        posting_key,
        version_number,
        any_value(content_hash)  as content_hash,
        min(observed_at)         as valid_from,
        max(observed_at)         as last_observed_at,
        count(*)                 as n_observations
    from islands
    group by posting_key, version_number
)

select
    posting_key || '#' || version_number                                          as posting_version_key,
    posting_key,
    version_number,
    content_hash,
    valid_from,
    last_observed_at,
    lead(valid_from) over (partition by posting_key order by version_number)    as valid_to,
    lead(valid_from) over (partition by posting_key order by version_number) is null as is_current_version,
    n_observations
from versions
