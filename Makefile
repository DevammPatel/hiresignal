.PHONY: setup run test lint app docs clean

setup:          ## install everything (Python 3.12 via uv)
	uv sync --python 3.12

run:            ## full daily pipeline: extract -> enrich -> dbt -> ml -> evals -> embed -> report
	uv run hiresignal run

test:           ## unit tests + dbt data tests/unit tests
	uv run pytest
	uv run hiresignal build

lint:
	uv run ruff check src tests app

app:            ## launch the Streamlit app on :8501
	uv run hiresignal app

docs:           ## dbt docs (lineage graph) -> transform/target/index.html
	uv run hiresignal docs

clean:
	rm -rf transform/target transform/logs .pytest_cache .ruff_cache
