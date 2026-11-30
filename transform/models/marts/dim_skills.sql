select skill_id, skill_name, category, vendor_company_key
from {{ ref('skill_taxonomy') }}
