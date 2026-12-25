"""Adapters for the three public ATS job-board APIs.

All three are *official, documented, unauthenticated* endpoints that companies expose so their
openings can be embedded on career sites — which is why using them is fine, unlike scraping
LinkedIn/Indeed (prohibited by their ToS).

  Greenhouse  https://developers.greenhouse.io/job-board.html
  Lever       https://github.com/lever/postings-api
  Ashby       https://developers.ashbyhq.com/docs/public-job-posting-api
"""

from __future__ import annotations

from typing import Any

from hiresignal.enrich.text import html_to_text
from hiresignal.sources.base import (
    CanonicalPosting,
    FetchResult,
    parse_ts,
    period_from_interval,
)


def _json_or_none(resp) -> Any:
    try:
        return resp.json()
    except ValueError:
        return None


class Greenhouse:
    name = "greenhouse"
    volatile_keys = frozenset()
    touch_field = "updated_at"

    def fetch(self, client, slug: str) -> FetchResult:
        url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"
        # pay_transparency=true adds structured pay ranges (pay_input_ranges) to every job.
        resp = client.get(url, params={"content": "true", "pay_transparency": "true"})
        if resp.status_code == 404:
            return FetchResult(self.name, slug, "not_found", 404)
        data = _json_or_none(resp)
        if resp.status_code != 200 or not isinstance(data, dict) or "jobs" not in data:
            return FetchResult(self.name, slug, "error", resp.status_code, error=resp.text[:300])
        name = data["jobs"][0].get("company_name") if data["jobs"] else None
        return FetchResult(self.name, slug, "ok", 200, data["jobs"], board_name=name)

    def job_id(self, payload: dict[str, Any]) -> str:
        return str(payload["id"])

    def normalize(self, p: dict[str, Any], slug: str) -> CanonicalPosting:
        offices = [o.get("location") or o.get("name") for o in (p.get("offices") or []) if o]
        loc = (p.get("location") or {}).get("name")
        ranges = p.get("pay_input_ranges") or []
        smin = smax = cur = period = None
        if ranges:
            r = ranges[0]  # first range = primary geo zone in practically every board we sampled
            smin = (r.get("min_cents") or 0) / 100 or None
            smax = (r.get("max_cents") or 0) / 100 or None
            cur = r.get("currency_type")
            period = period_from_interval(None, smax)
        depts = [d.get("name") for d in (p.get("departments") or []) if d.get("name")]
        return CanonicalPosting(
            source=self.name,
            company_slug=slug,
            job_id=self.job_id(p),
            company_name=p.get("company_name"),
            title=(p.get("title") or "").strip(),
            department=depts[0] if depts else None,
            location_raw=loc,
            locations_all=[x for x in ([loc] + offices) if x],
            published_at=parse_ts(p.get("first_published")),
            updated_at=parse_ts(p.get("updated_at")),
            url=p.get("absolute_url"),
            description_text=html_to_text(p.get("content")),
            ats_salary_min=smin,
            ats_salary_max=smax,
            ats_salary_currency=cur,
            ats_salary_period=period,
            ats_salary_ranges_n=len(ranges),
        )


class Lever:
    name = "lever"
    volatile_keys = frozenset()
    touch_field = None

    def fetch(self, client, slug: str) -> FetchResult:
        resp = client.get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
        if resp.status_code == 404:
            return FetchResult(self.name, slug, "not_found", 404)
        data = _json_or_none(resp)
        if resp.status_code != 200 or not isinstance(data, list):
            return FetchResult(self.name, slug, "error", resp.status_code, error=resp.text[:300])
        return FetchResult(self.name, slug, "ok", 200, data, board_name=slug)

    def job_id(self, payload: dict[str, Any]) -> str:
        return str(payload["id"])

    def normalize(self, p: dict[str, Any], slug: str) -> CanonicalPosting:
        cats = p.get("categories") or {}
        parts = [p.get("openingPlain") or "", p.get("descriptionBodyPlain") or p.get("descriptionPlain") or ""]
        for lst in p.get("lists") or []:
            parts.append(lst.get("text") or "")
            parts.append(html_to_text(lst.get("content")))
        parts.append(p.get("additionalPlain") or "")
        sr = p.get("salaryRange") or {}
        wt = (p.get("workplaceType") or "").lower() or None
        return CanonicalPosting(
            source=self.name,
            company_slug=slug,
            job_id=self.job_id(p),
            company_name=None,
            title=(p.get("text") or "").strip(),
            department=cats.get("department"),
            team=cats.get("team"),
            employment_type=cats.get("commitment"),
            location_raw=cats.get("location"),
            locations_all=cats.get("allLocations") or ([cats["location"]] if cats.get("location") else []),
            workplace_type=None if wt in (None, "unspecified") else wt,
            country_code=p.get("country"),
            published_at=parse_ts(p.get("createdAt")),
            url=p.get("hostedUrl"),
            description_text="\n\n".join(x.strip() for x in parts if x and x.strip()),
            ats_salary_min=sr.get("min"),
            ats_salary_max=sr.get("max"),
            ats_salary_currency=sr.get("currency"),
            ats_salary_period=period_from_interval(sr.get("interval"), sr.get("max")) if sr else None,
            ats_salary_ranges_n=1 if sr else 0,
        )


class Ashby:
    name = "ashby"
    volatile_keys = frozenset()
    touch_field = None

    def fetch(self, client, slug: str) -> FetchResult:
        resp = client.get(
            f"https://api.ashbyhq.com/posting-api/job-board/{slug}", params={"includeCompensation": "true"}
        )
        if resp.status_code == 404:
            return FetchResult(self.name, slug, "not_found", 404)
        data = _json_or_none(resp)
        if resp.status_code != 200 or not isinstance(data, dict) or "jobs" not in data:
            return FetchResult(self.name, slug, "error", resp.status_code, error=resp.text[:300])
        return FetchResult(self.name, slug, "ok", 200, data["jobs"], board_name=slug)

    def job_id(self, payload: dict[str, Any]) -> str:
        return str(payload["id"])

    def normalize(self, p: dict[str, Any], slug: str) -> CanonicalPosting:
        comp = p.get("compensation") or {}
        salary = [c for c in (comp.get("summaryComponents") or []) if c.get("compensationType") == "Salary"]
        smin = smax = cur = period = None
        if salary:
            s = salary[0]
            smin, smax, cur = s.get("minValue"), s.get("maxValue"), s.get("currencyCode")
            period = period_from_interval(s.get("interval"), smax)
        secondary = [x.get("location") for x in (p.get("secondaryLocations") or []) if x.get("location")]
        addr = ((p.get("address") or {}).get("postalAddress") or {})
        wt = (p.get("workplaceType") or "").lower() or None
        if wt is None and p.get("isRemote"):
            wt = "remote"
        return CanonicalPosting(
            source=self.name,
            company_slug=slug,
            job_id=self.job_id(p),
            title=(p.get("title") or "").strip(),
            department=p.get("department"),
            team=p.get("team"),
            employment_type=p.get("employmentType"),
            location_raw=p.get("location"),
            locations_all=[x for x in [p.get("location"), *secondary] if x],
            workplace_type=wt,
            country_code=addr.get("addressCountry"),
            published_at=parse_ts(p.get("publishedAt")),
            url=p.get("jobUrl"),
            description_text=p.get("descriptionPlain") or html_to_text(p.get("descriptionHtml")),
            ats_salary_min=smin,
            ats_salary_max=smax,
            ats_salary_currency=cur,
            ats_salary_period=period,
            ats_salary_ranges_n=len(salary),
            is_listed=bool(p.get("isListed", True)),
        )


SOURCES = {s.name: s for s in (Greenhouse(), Lever(), Ashby())}
