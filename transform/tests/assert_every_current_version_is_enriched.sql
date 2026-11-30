-- Layer completeness: every posting's current content version must have an enrichment row.
-- fct_postings inner-joins the two, so a gap here would make postings silently disappear.
select v.posting_key, v.content_hash
from {{ ref('int_posting_versions') }} as v
left join {{ ref('stg_silver__postings_enriched') }} as e on e.content_hash = v.content_hash
where v.is_current_version
  and e.content_hash is null
