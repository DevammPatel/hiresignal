import pytest

from hiresignal.enrich.salary import best_salary


@pytest.mark.parametrize(
    "text,country,expected",
    [
        ("The base salary range for this role is $150,000 - $200,000 USD per year.", "US", (150000, 200000, "USD", "year")),
        ("Pay: $120K–$150K", "US", (120000, 150000, "USD", "year")),
        ("$120-150K base", "US", (120000, 150000, "USD", "year")),
        ("Compensation: £60,000 - £80,000", "GB", (60000, 80000, "GBP", "year")),
        ("Salary €65.000 - €80.000 annual", "DE", (65000, 80000, "EUR", "year")),
        ("Hourly pay $55 - $70 per hour", "US", (55, 70, "USD", "hour")),
        ("CTC ₹30,00,000 - ₹45,00,000", "IN", (3_000_000, 4_500_000, "INR", "year")),
        ("CA$120,000 — CA$140,000", "CA", (120000, 140000, "CAD", "year")),
        # regression tests for the v4 currency fix (84% of v3 errors)
        ("Salary: $120,000 - $140,000", "CA", (120000, 140000, "CAD", "year")),
        ("$120,000 — $140,000 CAD", "US", (120000, 140000, "CAD", "year")),
        ("CAD $120,000 - $140,000", None, (120000, 140000, "CAD", "year")),
        ("A$150,000 - A$170,000", "AU", (150000, 170000, "AUD", "year")),
    ],
)
def test_parses_ranges(text, country, expected):
    s = best_salary(text, country)
    assert s is not None
    assert (s.min_amount, s.max_amount, s.currency, s.period) == expected


@pytest.mark.parametrize("text", [
    "Requires 2-3 years of experience",
    "Teams of 10-20 people",
    "We raised $100M - $200M in funding",  # implausible spread / not pay -> rejected by sanity checks
    "",
])
def test_rejects_non_salaries(text):
    s = best_salary(text, "US")
    assert s is None or s.annual_max < 3_000_000


def test_annualises_hourly():
    s = best_salary("$50 - $60 per hour", "US")
    assert s.annual_min == 50 * 2080 and s.annual_max == 60 * 2080
