"""Taxonomy-based skill extraction.

Why rules first (and an LLM only second): it is free, deterministic, explainable, and runs on 30k
postings in seconds. Each skill has regex aliases; ambiguous names (R, Go, Rust, Excel, Ray) are
case-sensitive with context lookarounds. Vendor self-mentions are dropped (Snowflake's own
postings shouldn't count as demand for Snowflake).
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from functools import lru_cache

from hiresignal import config

_LEFT = r"(?<![A-Za-z0-9_])"
_RIGHT = r"(?![A-Za-z0-9_])"


@dataclass(frozen=True)
class Skill:
    skill_id: str
    name: str
    category: str
    pattern: re.Pattern
    vendor_company_key: str | None


@lru_cache(maxsize=1)
def load_taxonomy() -> tuple[Skill, ...]:
    skills = []
    with config.TAXONOMY_CSV.open() as fh:
        for row in csv.DictReader(fh):
            flags = 0 if row["case_sensitive"].strip() == "1" else re.IGNORECASE
            pattern = re.compile(f"{_LEFT}(?:{row['aliases']}){_RIGHT}", flags)
            skills.append(
                Skill(row["skill_id"], row["skill_name"], row["category"], pattern,
                      row["vendor_company_key"].strip() or None)
            )
    return tuple(skills)


# Boilerplate that mentions tools for reasons other than the job (EEO, benefits, about-us blurbs
# are left in because they rarely mention tools; we only cut the legal tail which is long).
_TAIL = re.compile(r"\n(?:equal (?:employment )?opportunity|eeo statement|privacy notice|"
                   r"applicant privacy|pay transparency)", re.I)


def relevant_text(title: str, description: str) -> str:
    m = _TAIL.search(description or "")
    body = description[: m.start()] if m else (description or "")
    return f"{title}\n{body}"


def extract_skills(title: str, description: str, company_key: str | None = None) -> list[str]:
    text = relevant_text(title, description)
    found = []
    for s in load_taxonomy():
        if s.vendor_company_key and company_key and s.vendor_company_key == company_key:
            continue
        if s.pattern.search(text):
            found.append(s.skill_id)
    return found
