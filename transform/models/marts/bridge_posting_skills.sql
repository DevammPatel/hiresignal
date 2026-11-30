-- Many-to-many bridge between postings and skills (exploded once here, reused everywhere).
select
    f.posting_key,
    unnest(f.skills) as skill_id
from {{ ref('fct_postings') }} as f
