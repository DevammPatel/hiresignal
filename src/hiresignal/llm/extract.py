"""LLM structured extraction: the fields rules can't do well (sponsorship, education, management,
fine-grained skills), validated by a Pydantic schema, cached by content hash so a posting is never
paid for twice, and scored against the same ATS ground truth as the regex parser.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Literal

import duckdb
import pyarrow as pa
from pydantic import BaseModel, Field

from hiresignal import config, lake
from hiresignal.llm.client import LLMClient

PROMPT_VERSION = "jobx-v1"


class JobExtraction(BaseModel):
    skills: list[str] = Field(default_factory=list, description="Concrete tools/languages/methods required or preferred")
    years_experience_min: int | None = Field(None, ge=0, le=30)
    education_min: Literal["none", "bachelor", "master", "phd", "unspecified"] = "unspecified"
    visa_sponsorship: Literal["yes", "no", "unspecified"] = "unspecified"
    is_people_manager: bool = False
    remote_policy: Literal["remote", "hybrid", "onsite", "unspecified"] = "unspecified"
    salary_min: float | None = None
    salary_max: float | None = None
    salary_currency: str | None = None
    salary_period: Literal["year", "month", "hour", "unspecified"] = "unspecified"
    summary: str = Field("", max_length=300, description="One sentence: what this person will actually do")


SYSTEM = (
    "You extract structured facts from job postings. Only use information stated in the posting; "
    "use 'unspecified' or null when it is not stated. Do not guess salaries. Return JSON with keys: "
    + ", ".join(JobExtraction.model_fields)
)


def extract_one(client: LLMClient, title: str, text: str) -> JobExtraction:
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": f"TITLE: {title}\n\nPOSTING:\n{text[:7000]}"}]
    return client.structured(msgs, JobExtraction)


SCHEMA = pa.schema([("content_hash", pa.string()), ("model", pa.string()), ("prompt_version", pa.string()),
                    ("extracted_at", pa.timestamp("us", tz="UTC")), ("result_json", pa.string()),
                    ("error", pa.string())])


def run_llm_extraction(limit: int = 50) -> int:
    client = LLMClient()
    if not client.available:
        print("LLM not configured (set LLM_BASE_URL / LLM_MODEL / LLM_API_KEY in .env) - skipping.")
        return 0
    out_dir = lake.table_dir("llm_extractions", "silver")
    done = ""
    if out_dir.exists() and any(out_dir.rglob("*.parquet")):
        done = (f"and e.content_hash not in (select content_hash from read_parquet("
                f"{lake.sql_path(lake.glob('llm_extractions', 'silver'))}) where model = '{client.model}' "
                f"and prompt_version = '{PROMPT_VERSION}')")
    rows = duckdb.sql(
        f"""select e.content_hash, e.title, e.description_text
            from read_parquet({lake.sql_path(lake.glob('postings_enriched', 'silver'))}) e
            where e.is_data_ai and e.extractor_version = '{config.EXTRACTOR_VERSION}' {done}
            order by hash(e.content_hash) limit {int(limit)}"""
    ).fetchall()
    results = []
    for h, title, text in rows:
        try:
            res = extract_one(client, title, text)
            results.append(dict(content_hash=h, model=client.model, prompt_version=PROMPT_VERSION,
                                extracted_at=datetime.now(UTC), result_json=res.model_dump_json(), error=None))
        except Exception as exc:  # noqa: BLE001 - keep going, log the failure
            results.append(dict(content_hash=h, model=client.model, prompt_version=PROMPT_VERSION,
                                extracted_at=datetime.now(UTC), result_json=None, error=str(exc)[:300]))
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    lake.write_rows("llm_extractions", results, "", run_id, layer="silver", schema=SCHEMA, partition=f"model={client.model.replace('/', '_')}")
    print(f"llm-extract: {len(results)} postings, {sum(r['error'] is None for r in results)} ok, usage={client.usage}")
    print(json.dumps(evaluate_llm(), indent=2))
    return len(results)


def evaluate_llm() -> dict:
    """Agreement of the LLM with (a) ATS salary ground truth and (b) the rule-based skill extractor."""
    llm = lake.sql_path(lake.glob("llm_extractions", "silver"))
    enr = lake.sql_path(lake.glob("postings_enriched", "silver"))
    df = duckdb.sql(
        f"""select l.result_json, e.ats_salary_min, e.ats_salary_max, e.skills
            from read_parquet({llm}) l join read_parquet({enr}) e using (content_hash)
            where l.error is null and e.extractor_version = '{config.EXTRACTOR_VERSION}'"""
    ).df()
    if df.empty:
        return {}
    sal_hits = sal_n = 0
    jacc = []
    for r in df.itertuples():
        x = JobExtraction.model_validate_json(r.result_json)
        if r.ats_salary_max and x.salary_max:
            sal_n += 1
            sal_hits += abs(x.salary_max - r.ats_salary_max) <= 0.02 * r.ats_salary_max
        llm_sk = {s.lower() for s in x.skills}
        rule_sk = {s.lower().replace("_", " ") for s in (r.skills if r.skills is not None else [])}
        if llm_sk or rule_sk:
            jacc.append(len(llm_sk & rule_sk) / max(1, len(llm_sk | rule_sk)))
    return {"n": len(df), "salary_max_match_vs_ats": round(sal_hits / sal_n, 4) if sal_n else None,
            "n_salary_pairs": sal_n, "skills_jaccard_vs_rules_mean": round(sum(jacc) / len(jacc), 4) if jacc else None}
