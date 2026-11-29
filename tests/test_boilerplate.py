from hiresignal.enrich.boilerplate import boilerplate_lines, find_boilerplate, line_key, strip_lines
from hiresignal.enrich.skills import extract_skills

ABOUT = "Acme is the data platform for AI, trusted by teams on Databricks and Snowflake."
STACK = "• You know Python, Airflow and dbt."

ROLES = [("Account Executive", "sales", "Sell to enterprises."),
         ("Recruiter", "people_recruiting", "Hire great people."),
         ("Data Engineer", "data_engineering", f"Build pipelines in Spark.\n{STACK}"),
         ("ML Engineer", "ml_engineering", f"Train models in PyTorch.\n{STACK}"),
         ("Backend Engineer", "software_engineering", f"Write Go services.\n{STACK}")]


def _acme(about: str = ABOUT, roles=ROLES):
    return [("acme", title, family, f"About Acme\n{about}\n\nAbout the role\n{body}") for title, family, body in roles]


def test_about_paragraph_repeated_in_sales_roles_is_boilerplate():
    rows = _acme()
    bp = find_boilerplate(rows)["acme"]
    assert line_key(ABOUT) in bp
    text = rows[2][3]  # the data engineer
    assert {"databricks", "snowflake"} <= set(extract_skills("Data Engineer", text, "acme"))
    core = strip_lines(text, boilerplate_lines(text, bp))
    found = set(extract_skills("Data Engineer", core, "acme"))
    assert {"spark", "python", "airflow", "dbt"} <= found
    assert not {"databricks", "snowflake"} & found


def test_requirements_shared_only_by_technical_roles_stay():
    # The stack line is in 3 of 5 titles, but no sales or recruiting posting carries it: it's about the job.
    assert line_key(STACK) not in find_boilerplate(_acme())["acme"]


def test_small_companies_and_reposted_titles():
    assert find_boilerplate(_acme(roles=ROLES[:4])) == {}  # 4 titles: too few to tell
    # The data engineer job posted in 4 cities counts once: the line is then in 2 of 5 titles, not 5 of 8 postings.
    line = "Experience with Snowflake is a plus."
    roles = [(t, f, b + (f"\n{line}" if t in {"Data Engineer", "Account Executive"} else "")) for t, f, b in ROLES]
    rows = _acme(roles=roles)
    rows += [rows[2]] * 3
    assert line_key(line) not in find_boilerplate(rows)["acme"]


def test_line_matching_ignores_bullets_case_and_punctuation():
    text = "Intro\n• ACME is great.\nRole: build things\n  acme  is great  "
    keys = frozenset({line_key("acme is great")})
    assert boilerplate_lines(text, keys) == [1, 3]
    assert strip_lines(text, [1, 3]) == "Intro\nRole: build things"
    assert strip_lines(text, []) == text and boilerplate_lines(text, None) == []
