"""Hacker News "Ask HN: Who is hiring?" monthly threads via the free Algolia HN API.

Unlike the ATS feeds these are *unstructured* free-text comments, which makes them the ideal
showcase for LLM extraction (see hiresignal.llm). The rule-based parser here handles the
common ``Company | Role | Location | ...`` header convention.
"""

from __future__ import annotations

import re
from typing import Any

from hiresignal.enrich.text import html_to_text
from hiresignal.sources.base import CanonicalPosting, FetchResult, parse_ts

ALGOLIA = "https://hn.algolia.com/api/v1"
_ROLE_WORDS = re.compile(
    r"engineer|developer|scientist|analyst|architect|designer|manager|lead|head of|director|"
    r"researcher|sre|devops|founding|intern|specialist|consultant|administrator|recruiter|"
    r"product|marketing|sales|ops|operations|writer|data|ml|ai",
    re.I,
)
_LOC_HINT = re.compile(
    r"remote|onsite|on-site|hybrid|\b[A-Z][a-z]+,\s?[A-Z]{2}\b|new york|nyc|san francisco|sf\b|bay area|"
    r"london|berlin|toronto|seattle|boston|austin|chicago|los angeles|amsterdam|paris|europe|usa|\bus\b",
    re.I,
)


class HackerNewsWhoIsHiring:
    name = "hackernews"
    volatile_keys = frozenset({"points", "children"})  # replies/votes change; the job text doesn't
    touch_field = None

    def latest_thread(self, client) -> dict[str, Any] | None:
        resp = client.get(
            f"{ALGOLIA}/search_by_date", params={"tags": "story,author_whoishiring", "hitsPerPage": 20}
        )
        for hit in resp.json().get("hits", []):
            if "who is hiring" in (hit.get("title") or "").lower():
                return hit
        return None

    def fetch(self, client, slug: str = "latest") -> FetchResult:
        try:
            thread = self.latest_thread(client) if slug == "latest" else {"objectID": slug, "title": None}
            if not thread:
                return FetchResult(self.name, slug, "not_found", 404)
            resp = client.get(f"{ALGOLIA}/items/{thread['objectID']}")
            if resp.status_code != 200:
                return FetchResult(self.name, slug, "error", resp.status_code, error=resp.text[:300])
            item = resp.json()
        except Exception as exc:  # noqa: BLE001 - surface any failure in the fetch log
            return FetchResult(self.name, slug, "error", None, error=str(exc)[:300])
        payloads = []
        for child in item.get("children") or []:
            if not child.get("text"):  # deleted / flagged
                continue
            payloads.append(
                {
                    "id": child["id"],
                    "created_at": child.get("created_at"),
                    "author": child.get("author"),
                    "text": child["text"],
                    "thread_id": item.get("id"),
                    "thread_title": item.get("title") or thread.get("title"),
                }
            )
        # One logical "board" per source keeps closure logic uniform; slug pins the thread month.
        return FetchResult(self.name, "whoishiring", "ok", 200, payloads, board_name=item.get("title"))

    def job_id(self, payload: dict[str, Any]) -> str:
        return str(payload["id"])

    @staticmethod
    def parse_header(text: str) -> dict[str, str | None]:
        first = text.strip().split("\n", 1)[0]
        parts = [p.strip() for p in re.split(r"\s+[|•]\s+|\s\|\s?|\s?\|\s", first) if p.strip()]
        out: dict[str, str | None] = {"company": None, "title": None, "location": None}
        if len(parts) < 2:
            return out
        out["company"] = re.sub(r"\(.*?\)", "", parts[0]).strip()[:120] or None
        for p in parts[1:]:
            if out["title"] is None and _ROLE_WORDS.search(p) and not p.lower().startswith("http"):
                out["title"] = p[:200]
            elif out["location"] is None and _LOC_HINT.search(p):
                out["location"] = p[:200]
        return out

    def normalize(self, p: dict[str, Any], slug: str) -> CanonicalPosting:
        text = html_to_text(p.get("text"))
        hdr = self.parse_header(text)
        low = text[:600].lower()
        wt = "remote" if "remote" in low else "hybrid" if "hybrid" in low else (
            "onsite" if ("onsite" in low or "on-site" in low) else None
        )
        return CanonicalPosting(
            source=self.name,
            company_slug=slug,
            job_id=self.job_id(p),
            company_name=hdr["company"],
            title=hdr["title"] or "(unparsed HN post)",
            location_raw=hdr["location"],
            locations_all=[hdr["location"]] if hdr["location"] else [],
            workplace_type=wt,
            published_at=parse_ts(p.get("created_at")),
            url=f"https://news.ycombinator.com/item?id={p['id']}",
            description_text=text,
        )
