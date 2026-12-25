import numpy as np
import pandas as pd

from hiresignal.ml.survival import fit_curve, fit_survival, prepare

NOW = pd.Timestamp("2026-12-25", tz="UTC")


def posting(age_seen, age_end, closed_reason=None, **kw):
    """A posting first seen at `age_seen` days old and last known at `age_end` days old."""
    listed = NOW - pd.to_timedelta(age_end, unit="D")
    row = dict(role_family="data_science", published_at=listed, first_seen_at=listed + pd.to_timedelta(age_seen, unit="D"),
               last_seen_at=NOW, closed_detected_at=NOW if closed_reason else pd.NaT, closed_reason=closed_reason,
               days_listed=int(age_end), is_evergreen=False)
    return row | kw


def test_prepare_counts_time_only_from_when_we_started_watching():
    d = prepare(pd.DataFrame([posting(200, 210, "delisted"), posting(0, 5), posting(3, 3), posting(0, 9, "board_removed")]))
    assert d["entry"].round().tolist() == [200, 0, 0]  # the posting seen only once carries no information
    assert d["duration"].round().tolist() == [210, 5, 9]
    assert d["event"].tolist() == [True, False, False]  # a vanished board is not a filled job


def test_old_survivors_do_not_inflate_time_to_close():
    """Simulate what happens in production: a market that has run for years, watched for only 30 days."""
    rng = np.random.default_rng(0)
    true_median = 50
    n = 12000
    start_age = rng.uniform(0, 400, n)  # when each job was posted, in days before tracking ended
    life = rng.exponential(true_median / np.log(2), n)
    window = 30
    rows = []
    for a, life_days in zip(start_age, life, strict=True):
        seen_at = max(0.0, a - window)
        if life_days <= seen_at:
            continue  # closed before we ever looked: invisible to us
        closed = life_days < a
        rows.append(posting(seen_at, min(life_days, a), "delisted" if closed else None))
    d = prepare(pd.DataFrame(rows))
    _, median = fit_curve(d)
    assert abs(median - true_median) < 5
    _, naive = fit_curve(d.assign(entry=0.0))
    assert naive > 2 * true_median  # what the first version reported


def test_nothing_is_published_without_enough_closures():
    curves, status = fit_survival(pd.DataFrame([posting(0, 5, "delisted")] * 3 + [posting(0, 9)] * 50))
    assert curves.empty and not status["published"] and "message" in status
