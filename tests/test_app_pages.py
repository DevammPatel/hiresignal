"""Opens every app page headlessly against a real build and uses its main control.

Needs data, so it only runs on request:  HIRESIGNAL_APP_SMOKE=1 uv run pytest tests/test_app_pages.py
With no local warehouse it downloads the published build first, which is exactly what the hosted app does.
"""

import os
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(not os.getenv("HIRESIGNAL_APP_SMOKE"), reason="set HIRESIGNAL_APP_SMOKE=1 to run")
APP = Path(__file__).resolve().parents[1] / "app"
RESUME = ("Data engineer with 4 years of experience building pipelines in Python, SQL, Airflow, dbt, Spark and Snowflake "
          "on AWS. Designed data models, wrote data quality tests and ran Kafka streaming jobs.")


@pytest.fixture
def app(monkeypatch):
    from streamlit.testing.v1 import AppTest

    monkeypatch.syspath_prepend(str(APP))
    at = AppTest.from_file(str(APP / "streamlit_app.py"), default_timeout=180).run()
    assert not at.exception, at.exception
    return at


@pytest.mark.parametrize("page", sorted(p.stem for p in (APP / "views").glob("*.py")))
def test_page_opens(app, page):
    app.switch_page(f"views/{page}.py").run()
    assert not app.exception, app.exception
    assert not app.error, [e.value for e in app.error]
    assert app.title[0].value


def test_trends_shows_the_history(app):
    from hs_ui import has_column

    if not has_column("marts.mart_skill_weekly", "week_start"):
        pytest.skip("the published build is older than this page")
    app.switch_page("views/trends.py").run()
    assert not app.info, [i.value for i in app.info]
    assert len(app.metric) == 4 and app.metric[3].value.endswith("days")
    app.segmented_control[0].set_value("analytics_engineering").run()  # a small family, with little history
    assert not app.exception and not app.error


def test_sql_console_runs_after_visiting_another_page(app):
    app.switch_page("views/ask.py").run()
    app.button[0].click().run()
    assert not app.error, [e.value for e in app.error]
    assert len(app.dataframe[0].value) == 7
    app.text_area[0].set_value("drop table marts.fct_postings").run()
    app.button[0].click().run()
    assert "Blocked by guardrails" in app.error[0].value


def test_matcher_ranks_real_jobs(app):
    app.switch_page("views/matcher.py").run()
    app.text_area[0].set_value(RESUME).run()
    app.button[0].click().run()
    assert not app.exception, app.exception
    top = app.dataframe[0].value
    assert len(top) == 25 and top.title.head(10).str.contains("Data|Analytics", regex=True).sum() >= 7


def test_home_page_sends_a_resume_straight_to_its_matches(app):
    assert app.title[0].value.startswith("Find the data & AI job")
    app.button[0].click().run()
    assert app.warning and app.title[0].value.startswith("Find the")  # nothing pasted yet: say so and stay
    app.text_area[0].set_value(RESUME)
    app.button[0].click().run()
    assert not app.exception, app.exception
    assert app.title[0].value == "Resume matcher" and app.text_area[0].value == RESUME
    assert len(app.dataframe[0].value) == 25


def test_home_page_role_choice_changes_it_and_carries_over(app):
    everything = app.metric[0].value
    app.button_group[0].set_value("data_engineering").run()
    assert not app.exception and app.metric[0].value != everything
    app.switch_page("views/jobs.py").run()
    assert app.multiselect[0].value == ["data_engineering"]


def test_salary_estimate_is_ordered(app):
    app.switch_page("views/salaries.py").run()
    app.button[0].click().run()
    low, mid, high = (float(m.value.strip("$k").replace(",", "")) for m in app.metric[-3:])
    assert low < mid < high


def test_job_filters_narrow_the_list(app):
    app.switch_page("views/jobs.py").run()
    everything = len(app.dataframe[0].value)
    app.multiselect[0].select("data_engineering").run()
    some = app.dataframe[0].value
    assert not app.exception and 0 < len(some) < everything and set(some.role_family) == {"Data engineering"}
