from hiresignal.enrich.text import html_to_text
from hiresignal.sources.ats import Ashby, Greenhouse, Lever
from hiresignal.sources.base import content_hash, period_from_interval
from hiresignal.sources.hackernews import HackerNewsWhoIsHiring


def test_content_hash_is_order_insensitive_and_ignores_volatile_keys():
    a = {"id": 1, "title": "DE", "points": 5}
    b = {"title": "DE", "id": 1, "points": 99}
    assert content_hash(a, frozenset({"points"})) == content_hash(b, frozenset({"points"}))
    assert content_hash(a) != content_hash(b)


def test_html_to_text_handles_double_escaped_greenhouse_html():
    raw = "&lt;p&gt;Hello &amp;amp; welcome&lt;/p&gt;&lt;ul&gt;&lt;li&gt;Python&lt;/li&gt;&lt;li&gt;SQL&lt;/li&gt;&lt;/ul&gt;"
    assert html_to_text(raw) == "Hello & welcome\n\n• Python\n\n• SQL"


def test_period_inference():
    assert period_from_interval("1 YEAR") == "year"
    assert period_from_interval("per-hour-wage") == "hour"
    assert period_from_interval(None, 85.0) == "hour"
    assert period_from_interval(None, 185000.0) == "year"


def test_greenhouse_normalize_uses_structured_pay():
    p = {"id": 7, "title": "Data Engineer", "company_name": "Acme", "location": {"name": "Austin, TX"},
         "first_published": "2026-11-01T10:00:00-05:00", "updated_at": "2026-11-02T10:00:00-05:00",
         "absolute_url": "https://x", "content": "&lt;p&gt;Build pipelines&lt;/p&gt;",
         "pay_input_ranges": [{"min_cents": 15000000, "max_cents": 20000000, "currency_type": "USD"}]}
    c = Greenhouse().normalize(p, "acme")
    assert (c.ats_salary_min, c.ats_salary_max, c.ats_salary_currency, c.ats_salary_period) == (150000, 200000, "USD", "year")
    assert c.description_text == "Build pipelines"


def test_ashby_and_lever_normalize():
    a = Ashby().normalize({"id": "u1", "title": "ML Engineer", "isRemote": True, "descriptionPlain": "x",
                           "compensation": {"summaryComponents": [{"compensationType": "Salary", "interval": "1 YEAR",
                                                                   "currencyCode": "USD", "minValue": 1, "maxValue": 2}]}},
                          "acme")
    assert a.workplace_type == "remote" and a.ats_salary_period == "year"
    lv = Lever().normalize({"id": "l1", "text": "Analyst", "categories": {"location": "NYC"}, "createdAt": 1764000000000,
                            "workplaceType": "unspecified", "lists": [{"text": "Req", "content": "<li>SQL</li>"}]}, "acme")
    assert lv.workplace_type is None and "SQL" in lv.description_text


def test_hn_header_parsing():
    h = HackerNewsWhoIsHiring.parse_header("Acme AI | Senior Data Engineer | Remote (US) | $180k-$220k\nWe build...")
    assert h["company"] == "Acme AI" and h["title"] == "Senior Data Engineer" and "Remote" in h["location"]


def test_a_touched_timestamp_is_not_a_new_version(tmp_path, monkeypatch):
    import json

    from hiresignal import config, lake
    from hiresignal.sources.base import touch_key

    def raw(title, touched):
        return json.dumps({"id": 1, "title": title, "updated_at": touched, "content": 'Größe \\"updated_at\\"'},
                          ensure_ascii=False, separators=(",", ":"))

    monkeypatch.setattr(config, "LAKE_DIR", tmp_path)
    rows = [dict(run_id=r, source="greenhouse", content_hash=h, payload_json=raw(t, u))
            for r, h, t, u in (("r1", "h1", "Data Engineer", "2026-12-01"), ("r2", "h2", "Data Engineer", "2026-12-02"),
                               ("r3", "h3", "Senior Data Engineer", "2026-12-03"))]
    lake.write_rows("payloads", rows, "2026-12-01", "r1")
    keys = lake.touch_keys("greenhouse", "updated_at")
    assert keys[touch_key(raw("Data Engineer", "2026-12-09"), "updated_at")] == "h2"  # the latest identical copy
    assert touch_key(raw("Staff Data Engineer", "2026-12-09"), "updated_at") not in keys
    assert lake.touch_keys("lever", "updated_at") == {}
