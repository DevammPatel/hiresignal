-- Long text lives in its own table so analytical scans of fct_postings stay fast.
-- Only open, canonical postings: this feeds search, embeddings and the resume matcher.
-- boilerplate_lines: lines of the text the employer repeats across its postings (About us, benefits, legal);
-- skills and the matcher's resume-side reading skip them (enrich/boilerplate.py).
select
    f.posting_key,
    e.description_text,
    coalesce(e.boilerplate_lines, [])::INTEGER[]      as boilerplate_lines
from {{ ref('fct_postings') }} as f
inner join {{ ref('stg_silver__postings_enriched') }} as e on e.content_hash = f.content_hash
where f.is_open and not f.is_duplicate
