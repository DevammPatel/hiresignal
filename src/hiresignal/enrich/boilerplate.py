"""Employer boilerplate: lines a company repeats across its postings (About us, mission, benefits, legal notices).

Skills named there describe the employer, not the job. Anthropic's About paragraph cites its research on GPT-3 and
interpretability, so every Anthropic posting, sales roles included, would list the OpenAI API as a skill. A tagline
such as "the agentic enterprise" adds AI agents to every posting at that company. On the 2026-11-27 data, 36% of
description characters were boilerplate, and 6,917 of 29,528 open postings listed a skill only because of it (ADR 0012).

Rule: within a company with at least `MIN_TITLES` distinct job titles, a line is boilerplate when it appears in at
least half of those titles and in at least one non-technical role (sales, legal, operations, ...). A line that even
the sales postings carry describes the company. A requirement block shared only by technical roles stays, and
the same job posted in several cities counts once. The reference set is each company's live postings (the pipeline
picks them), so the rule follows the company's current template rather than its history.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from collections.abc import Iterable

NON_TECHNICAL_FAMILIES = frozenset({"sales", "marketing", "legal_finance", "people_recruiting", "customer_support",
                                    "operations", "design", "program_management", "risk_compliance"})
MIN_TITLES = 5
MIN_SHARE = 0.5

_BULLET = re.compile(r"^[•\-*·]\s*")
_WS = re.compile(r"\s+")


def line_key(line: str) -> str:
    """Lines are compared without bullets, case, repeated whitespace or trailing punctuation."""
    return _WS.sub(" ", _BULLET.sub("", line.strip())).strip(" .;:,").lower()


def find_boilerplate(postings: Iterable[tuple[str, str, str | None, str | None]]) -> dict[str, frozenset[str]]:
    """Boilerplate line keys per company, from (company_key, title, role_family, description_text) rows.
    The first row seen for a title stands for it, so pass rows in a stable order."""
    titles: dict[str, dict[str, tuple[str | None, frozenset[str]]]] = defaultdict(dict)
    for company, title, family, text in postings:
        if title not in titles[company]:
            titles[company][title] = (family, frozenset(line_key(x) for x in (text or "").split("\n")) - {""})
    found: dict[str, frozenset[str]] = {}
    for company, by_title in titles.items():
        if len(by_title) < MIN_TITLES:
            continue
        seen: Counter[str] = Counter()
        in_non_technical: set[str] = set()
        for family, keys in by_title.values():
            seen.update(keys)
            if family in NON_TECHNICAL_FAMILIES:
                in_non_technical |= keys
        need = MIN_SHARE * len(by_title)
        keys = frozenset(k for k, n in seen.items() if n >= need and k in in_non_technical)
        if keys:
            found[company] = keys
    return found


def boilerplate_lines(text: str | None, keys: frozenset[str] | None) -> list[int]:
    """Indexes of the text's lines (split on newlines) that are boilerplate."""
    if not keys or not text:
        return []
    return [i for i, line in enumerate(text.split("\n")) if line_key(line) in keys]


def strip_lines(text: str | None, lines: Iterable[int] | None) -> str:
    """The text without the given lines: what skills and the matcher read."""
    drop = set(lines) if lines is not None else set()
    if not drop or not text:
        return text or ""
    return "\n".join(x for i, x in enumerate(text.split("\n")) if i not in drop)
