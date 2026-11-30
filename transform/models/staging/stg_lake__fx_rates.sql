-- Latest ECB reference rate per currency, re-based from "units per EUR" to "USD per unit".
with latest as (
    select currency, per_eur, rate_date
    from {{ source('lake', 'fx_rates') }}
    qualify row_number() over (partition by currency order by rate_date desc, run_id desc) = 1
),

usd as (select per_eur as usd_per_eur from latest where currency = 'USD')

select
    latest.currency,
    latest.rate_date,
    latest.per_eur,
    usd.usd_per_eur / latest.per_eur as usd_per_unit
from latest
cross join usd
