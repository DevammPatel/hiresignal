"""Salary extraction from free text.

Handles: $150,000 - $200,000 | $150K–$200K | USD 150,000 to 200,000 | £60k-£80k | €65.000 - €80.000 |
$55 - $70/hour | ₹30,00,000 - ₹45,00,000 (Indian lakh grouping) | CA$120,000 — CA$140,000.

Accuracy is *measured*, not assumed: hiresignal.evals.salary_parser compares this parser against
the structured pay ranges the ATSs publish for the very same postings.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_CUR_SYM = {
    "$": "USD", "us$": "USD", "usd": "USD", "ca$": "CAD", "c$": "CAD", "cad": "CAD", "a$": "AUD",
    "aud": "AUD", "£": "GBP", "gbp": "GBP", "€": "EUR", "eur": "EUR", "₹": "INR", "inr": "INR",
    "rs.": "INR", "chf": "CHF", "s$": "SGD", "sgd": "SGD", "nz$": "NZD", "nzd": "NZD", "¥": "JPY",
    "jpy": "JPY", "sek": "SEK", "nok": "NOK", "dkk": "DKK", "pln": "PLN", "zł": "PLN", "r$": "BRL",
    "brl": "BRL", "mxn": "MXN", "hk$": "HKD", "hkd": "HKD", "ils": "ILS", "₪": "ILS",
}
_CUR = r"(?:US\$|CA\$|C\$|A\$|S\$|NZ\$|HK\$|R\$|USD|CAD|AUD|GBP|EUR|INR|CHF|SGD|NZD|JPY|SEK|NOK|DKK|PLN|BRL|MXN|HKD|ILS|Rs\.|[$£€₹¥₪]|zł)"
_NUM = r"\d{1,3}(?:[,.\s']\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d+)?"
def _amount(c1: str, n: str, k: str, c2: str) -> str:
    return rf"(?P<{c1}>{_CUR})?\s?(?P<{n}>{_NUM})\s?(?P<{k}>[kK](?![a-z]))?\s?(?P<{c2}>{_CUR})?"


_A1 = _amount("c1a", "n1", "k1", "c1b")
_A2 = _amount("c2a", "n2", "k2", "c2b")
RANGE_RE = re.compile(rf"{_A1}\s*(?:-|–|—|to|and|–|—)\s*{_A2}", re.IGNORECASE)
_PERIOD_RE = re.compile(
    r"(?P<hour>per hour|/\s?h(?:ou)?r\b|hourly|an hour|/hr)|(?P<month>per month|/\s?mo(?:nth)?\b|monthly)|"
    r"(?P<year>per year|per annum|annual|annually|/\s?y(?:ea)?r\b|a year|yearly|p\.a\.|base salary)",
    re.IGNORECASE,
)
_CONTEXT_RE = re.compile(r"salary|compensation|pay range|pay|base|wage|ote|earnings|range|rate", re.I)
_HOURS_PER_YEAR = 2080


@dataclass
class SalaryMatch:
    min_amount: float
    max_amount: float
    currency: str
    period: str  # hour | month | year
    snippet: str
    has_context: bool

    @property
    def annual_min(self) -> float:
        return self.min_amount * _ANNUALIZE[self.period]

    @property
    def annual_max(self) -> float:
        return self.max_amount * _ANNUALIZE[self.period]


_ANNUALIZE = {"hour": _HOURS_PER_YEAR, "month": 12, "year": 1, "week": 52, "day": 260}


def _to_number(raw: str, k: str | None) -> float | None:
    s = raw.strip().replace("'", "").replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", s):  # EU thousands: 65.000 / 1.200.000
        s = s.replace(".", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{2})*,\d{3}(?:\.\d{1,2})?", s):  # US 150,000 or IN 30,00,000
        s = s.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}", s):  # EU decimals 65.000,00
        s = s.replace(".", "").replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        v = float(s)
    except ValueError:
        return None
    if k:
        v *= 1000
    return v


_AMBIGUOUS = {"$", "¥"}
# Bare "$" means CAD in Canada, AUD in Australia...; "¥" is CNY in China, JPY in Japan.
_LOCAL_DOLLAR = {"CA": "CAD", "AU": "AUD", "SG": "SGD", "NZ": "NZD", "MX": "MXN", "HK": "HKD"}
_ISO_NEAR = re.compile(r"\b(USD|CAD|AUD|GBP|EUR|INR|CHF|SGD|NZD|JPY|CNY|SEK|NOK|DKK|PLN|BRL|MXN|HKD|ILS)\b")


def _currency(*tokens: str | None, country_code: str | None = None, prefix: str = "") -> str | None:
    """Explicit codes beat symbols; ambiguous symbols are resolved from the posting's country.

    Measured impact (evals/salary_parser): currency errors were 84% of all mismatches before this.
    """
    present = [t for t in tokens if t]
    explicit = [t for t in present if t.lower() not in _AMBIGUOUS]
    if explicit:
        return _CUR_SYM.get(explicit[0].lower())
    near = _ISO_NEAR.search(prefix)  # "CAD $120,000 - $140,000"
    if near:
        return near.group(1)
    if not present:
        return None
    if "$" in present:
        return _LOCAL_DOLLAR.get(country_code or "", "USD")
    return "CNY" if country_code == "CN" else "JPY"


def _infer_period(window: str, max_amount: float) -> str:
    m = _PERIOD_RE.search(window)
    if m:
        return m.lastgroup or "year"
    if max_amount < 300:
        return "hour"
    if max_amount < 25_000:
        return "month"
    return "year"


def parse_salary_ranges(text: str, country_code: str | None = None) -> list[SalaryMatch]:
    out: list[SalaryMatch] = []
    if not text:
        return out
    for m in RANGE_RE.finditer(text):
        cur = _currency(m.group("c1a"), m.group("c1b"), m.group("c2a"), m.group("c2b"),
                        country_code=country_code, prefix=text[max(0, m.start() - 6): m.start()])
        if not cur:  # require an explicit currency marker -> avoids "2-3 years", "10-20 people"
            continue
        k1, k2 = m.group("k1"), m.group("k2")
        lo = _to_number(m.group("n1"), k1 or k2)  # "$120-150K": the K applies to both ends
        hi = _to_number(m.group("n2"), k2 or k1)
        if lo is None or hi is None or lo <= 0 or hi <= 0:
            continue
        if lo > hi:
            lo, hi = hi, lo
        if hi > lo * 5:  # "$5 - $500,000" style garbage
            continue
        after = text[m.end(): m.end() + 60]
        before = text[max(0, m.start() - 160): m.start()]
        period = _infer_period(after + " " + before[-60:], hi)
        out.append(SalaryMatch(lo, hi, cur, period, text[max(0, m.start() - 60): m.end() + 30].replace("\n", " "),
                               bool(_CONTEXT_RE.search(before))))
    return out


def best_salary(text: str, country_code: str | None = None) -> SalaryMatch | None:
    """Pick the first range that sits next to salary vocabulary and is plausible as pay."""
    cands = [c for c in parse_salary_ranges(text, country_code) if _plausible(c)]
    if not cands:
        return None
    with_ctx = [c for c in cands if c.has_context]
    return (with_ctx or cands)[0]


def _plausible(c: SalaryMatch) -> bool:
    # Currency-agnostic sanity bounds on annualised amounts (FX happens later, in dbt).
    lo, hi = c.annual_min, c.annual_max
    if c.currency in ("INR", "JPY"):
        return lo >= 100_000 and hi <= 200_000_000
    return lo >= 8_000 and hi <= 3_000_000
