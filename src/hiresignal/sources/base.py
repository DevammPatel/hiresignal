"""Source contract. Every job source implements two things:

1. ``fetch(client, slug)`` -> FetchResult with the *raw* payloads (bronze layer, untouched).
2. ``normalize(payload, slug)`` -> CanonicalPosting (silver layer, one schema for all sources).

Keeping fetch and normalize separate means we can re-normalize years of raw history
whenever parsing improves, without re-hitting any API.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel


@dataclass
class FetchResult:
    source: str
    slug: str
    status: str  # ok | not_found | error
    http_status: int | None
    payloads: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None
    board_name: str | None = None


class CanonicalPosting(BaseModel):
    source: str
    company_slug: str
    job_id: str
    company_name: str | None = None
    title: str
    department: str | None = None
    team: str | None = None
    employment_type: str | None = None
    location_raw: str | None = None
    locations_all: list[str] = []
    workplace_type: str | None = None  # remote | hybrid | onsite | None (unknown)
    country_code: str | None = None
    published_at: datetime | None = None
    updated_at: datetime | None = None
    url: str | None = None
    description_text: str = ""
    # Structured compensation published by the ATS itself (pay-transparency fields).
    ats_salary_min: float | None = None
    ats_salary_max: float | None = None
    ats_salary_currency: str | None = None
    ats_salary_period: str | None = None  # year | month | hour
    ats_salary_ranges_n: int = 0
    is_listed: bool = True


class Source(Protocol):
    name: str
    volatile_keys: frozenset[str]
    touch_field: str | None  # a timestamp the ATS bumps even when nothing in the posting changed

    def fetch(self, client, slug: str) -> FetchResult: ...

    def job_id(self, payload: dict[str, Any]) -> str: ...

    def normalize(self, payload: dict[str, Any], slug: str) -> CanonicalPosting: ...


def content_hash(payload: dict[str, Any], volatile_keys: frozenset[str] = frozenset()) -> str:
    """Stable 128-bit fingerprint of a payload: key order and volatile fields don't matter."""
    stable = {k: v for k, v in payload.items() if k not in volatile_keys}
    blob = json.dumps(stable, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:32]


def touch_key_pattern(field_name: str) -> str:
    """Regex for one timestamp field in compact JSON. Same syntax in Python and DuckDB (RE2)."""
    return f'"{field_name}":"[^"]*",?'


def touch_key(payload_json: str, touch_field: str) -> str:
    """Fingerprint of a stored payload without its "last touched" stamp. `lake.touch_keys` is the SQL twin."""
    return hashlib.md5(re.sub(touch_key_pattern(touch_field), "", payload_json).encode("utf-8")).hexdigest()


def parse_ts(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):  # epoch millis (Lever)

        return datetime.fromtimestamp(value / 1000, tz=UTC)
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None


def period_from_interval(interval: str | None, max_value: float | None = None) -> str | None:
    """Map the many ways ATSs encode pay intervals onto year|month|hour."""
    if interval:
        s = interval.lower()
        if "hour" in s:
            return "hour"
        if "month" in s:
            return "month"
        if "week" in s:
            return "week"
        if "day" in s:
            return "day"
        if "year" in s or "annual" in s or "salary" in s:
            return "year"
    if max_value is not None:  # infer from magnitude when interval missing (Greenhouse)
        return "hour" if max_value < 1000 else "year"
    return None
