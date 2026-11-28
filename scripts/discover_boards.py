"""One-off research step: find which companies expose a public Greenhouse / Lever / Ashby board.

We probe a hand-curated list of ~400 data/AI/tech employers against all three ATS APIs and keep
the boards that exist *and* have open jobs. Output: transform/seeds/companies.csv (the ingestion seed).

    uv run python scripts/discover_boards.py
"""

from __future__ import annotations

import csv
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

from hiresignal import config
from hiresignal.http import PoliteClient

CANDIDATES = ["anthropic", "openai", "cohere", "mistral", "perplexity", "perplexityai", "huggingface", "scaleai", "runwayml", "runway", "stabilityai", "characterai", "inflectionai", "adept", "anyscale", "togetherai", "together", "fireworksai", "groq", "cerebrassystems", "sambanovasystems", "modal", "modallabs", "replicate", "pinecone", "weaviate", "qdrant", "chroma", "trychroma", "langchain", "llamaindex", "wandb", "clarifai", "elevenlabs", "synthesia", "jasper", "writer", "glean", "gleanwork", "harvey", "sierra", "decagon", "anysphere", "cursor", "codeium", "windsurf", "poolside", "magic", "cognition", "xai", "deepgram", "assemblyai", "speechmatics", "snorkelai", "labelbox", "lambda", "lambdalabs", "coreweave", "crusoe", "nscale", "baseten", "mosaicml", "databricks", "snowflake", "snowflakecomputing", "confluent", "fivetran", "airbyte", "dbtlabsinc", "dbtlabs", "astronomer", "dagster", "dagsterlabs", "prefect", "montecarlodata", "montecarlo", "hightouch", "census", "getcensus", "starburst", "starburstdata", "dremio", "clickhouse", "motherduck", "timescale", "cockroachlabs", "singlestore", "yugabyte", "planetscale", "supabase", "neon", "neondatabase", "redpanda", "redpandadata", "materialize", "imply", "rockset", "firebolt", "sigmacomputing", "hex", "hextechnologies", "modeanalytics", "thoughtspot", "metabase", "preset", "atlan", "alation", "collibra", "datadog", "grafanalabs", "elastic", "mongodb", "couchbase", "redis", "neo4j", "amplitude", "mixpanel", "heap", "posthog", "fullstory", "rudderstack", "snowplow", "segment", "tecton", "featureform", "hopsworks", "arize", "arizeai", "whylabs", "fiddler", "fiddlerlabs", "galileo", "braintrust", "humanloop", "vellum", "pydantic", "temporal", "temporaltechnologies", "airbnb", "stripe", "dropbox", "figma", "discord", "robinhood", "coinbase", "cloudflare", "gitlab", "twilio", "reddit", "pinterest", "lyft", "instacart", "doordash", "doordashusa", "airtable", "asana", "notion", "brex", "ramp", "plaid", "affirm", "chime", "sofi", "nubank", "revolut", "monzo", "wise", "klarna", "checkoutcom", "gusto", "rippling", "deel", "remote", "remotecom", "lattice", "carta", "mercury", "benchling", "flexport", "samsara", "verkada", "anduril", "palantir", "spacex", "relativity", "relativityspace", "rivian", "waymo", "aurora", "aurorainnovation", "zoox", "nuro", "faire", "etsy", "wayfair", "chewy", "peloton", "duolingo", "coursera", "udemy", "grammarly", "canva", "miro", "zapier", "webflow", "squarespace", "shopify", "hubspot", "zendesk", "intercom", "front", "attentive", "klaviyo", "braze", "iterable", "okta", "auth0", "1password", "bitwarden", "crowdstrike", "sentinelone", "wiz", "wizinc", "snyk", "tanium", "abnormalsecurity", "arcticwolf", "rubrik", "cohesity", "netskope", "zscaler", "vercel", "netlify", "hashicorp", "pulumi", "docker", "circleci", "atlassian", "linear", "retool", "postman", "sourcegraph", "replit", "framer", "loom", "calendly", "gopuff", "toast", "toasttab", "block", "squareup", "cashapp", "marqeta", "nerdwallet", "creditkarma", "betterment", "wealthfront", "opendoor", "compass", "zillow", "redfin", "roblox", "unity", "unity3d", "epicgames", "riotgames", "niantic", "twitch", "spotify", "soundcloud", "patreon", "substack", "medium", "quora", "nextdoor", "yelp", "tripadvisor", "expedia", "hopper", "getyourguide", "snap", "snapchat", "tiktok", "bytedance", "tempus", "flatironhealth", "komodohealth", "oscar", "oscarhealth", "devoted", "devotedhealth", "ro", "hims", "noom", "headspace", "calm", "zocdoc", "color", "23andme", "recursion", "recursionpharmaceuticals", "insitro", "ginkgobioworks", "kraken", "gemini", "circle", "chainalysis", "ripple", "consensys", "anchorage", "anchoragedigital", "fireblocks", "alchemy", "opensea", "uniswap", "uniswaplabs", "paxos", "datacamp", "brilliant", "khanacademy", "chegg", "quizlet", "outschool", "coda", "clickup", "mondaycom", "smartsheet", "box", "okta", "pagerduty", "newrelic", "dynatrace", "sumologic", "splunk", "honeycomb", "chronosphere", "lightstep", "launchdarkly", "split", "statsig", "optimizely", "amplitude", "contentful", "sanity", "algolia", "mapbox", "here", "foursquare", "carto", "planet", "planetlabs", "descript", "runwayml", "figma", "gong", "outreach", "salesloft", "apollo", "apolloio", "zoominfo", "clari", "highspot", "seismic", "gainsight", "vanta", "drata", "secureframe", "tines", "torq", "material", "materialsecurity", "chainguard", "socket", "semgrep", "sonar", "sonarsource", "harness", "jfrog", "cockroachdb", "scylladb", "aerospike", "pinecone", "zilliz", "vespa", "weights-biases", "cleanlab", "scale", "handshake", "angellist", "wellfound", "ycombinator", "greenhouse", "lever", "ashby", "workrise", "wealthsimple", "shopee", "grab", "gojek", "sea", "razorpay", "cred", "zepto", "swiggy", "zomato", "meesho", "groww", "phonepe", "paytm", "freshworks", "postman", "browserstack", "chargebee", "zeta", "sprinklr", "innovaccer", "druva", "icertis", "mindtickle", "atlan", "uniphore", "observeai", "yellowai", "hasura", "gupshup", "dream11", "sharechat", "unacademy", "byjus", "upgrad", "cars24", "spinny", "delhivery", "rapido", "ola", "urbancompany", "lenskart", "nykaa", "n26", "bunq", "adyen", "mollie", "personio", "celonis", "contentsquare", "dataiku", "doctolib", "alan", "qonto", "backmarket", "blablacar", "deliveroo", "bolt", "glovo", "cabify", "typeform", "factorial", "travelperk", "hellofresh", "zalando", "trivago", "delivery-hero", "deliveryhero", "getir", "gorillas", "wolt", "supercell", "king", "miro", "pleo", "lunar", "tink", "trustpilot", "onfido", "gocardless", "truelayer", "starlingbank", "cleo", "multiverse", "cera", "babylon", "benevolent", "cervest", "tractable", "wayve", "faculty", "synthesia", "peak", "lighthouse", "quantexa", "thoughtmachine", "shopify", "wealthsimple", "cohere", "ada", "coveo", "hootsuite", "clio", "benevity", "faire", "1password", "lightspeed", "dapperlabs", "canva", "atlassian", "safetyculture", "airwallex", "cultureamp", "employmenthero", "linktree"]


def probe(client: PoliteClient, ats: str, slug: str) -> dict | None:
    try:
        if ats == "greenhouse":
            r = client.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
            if r.status_code != 200:
                return None
            jobs = r.json().get("jobs", [])
            name = jobs[0].get("company_name") if jobs else None
            return {"n_jobs": len(jobs), "board_name": name}
        if ats == "lever":
            r = client.get(f"https://api.lever.co/v0/postings/{slug}", params={"mode": "json"})
            if r.status_code != 200 or not isinstance(r.json(), list):
                return None
            return {"n_jobs": len(r.json()), "board_name": None}
        if ats == "ashby":
            r = client.get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
            if r.status_code != 200:
                return None
            return {"n_jobs": len(r.json().get("jobs", [])), "board_name": None}
    except Exception:  # noqa: BLE001 - discovery is best-effort
        return None
    return None


def pretty(slug: str) -> str:
    return re.sub(r"(inc|hq|usa)$", "", slug).replace("-", " ").title()


def main() -> int:
    slugs = sorted(set(s.strip().lower() for s in CANDIDATES if s.strip()))
    tasks = [(ats, s) for s in slugs for ats in ("greenhouse", "lever", "ashby")]
    print(f"probing {len(slugs)} candidate slugs x 3 ATS = {len(tasks)} requests", file=sys.stderr)
    found: list[dict] = []
    with PoliteClient(per_host_limit=6, max_retries=2) as client, ThreadPoolExecutor(18) as pool:
        futs = {pool.submit(probe, client, ats, s): (ats, s) for ats, s in tasks}
        for i, fut in enumerate(as_completed(futs), 1):
            ats, slug = futs[fut]
            res = fut.result()
            if res and res["n_jobs"] > 0:
                found.append({"ats": ats, "slug": slug, **res})
            if i % 200 == 0:
                print(f"  {i}/{len(tasks)} probed, {len(found)} boards found", file=sys.stderr)

    # Same company can appear under two slugs (e.g. 'databricks' on two ATSs, or 'scale' vs 'scaleai').
    # Keep every (ats, slug) board but drop exact duplicates of the same board content size+name.
    rows = []
    for f in sorted(found, key=lambda r: (-r["n_jobs"], r["slug"])):
        rows.append(
            {
                "company": f["board_name"] or pretty(f["slug"]),
                "ats": f["ats"],
                "slug": f["slug"],
                "n_jobs_at_discovery": f["n_jobs"],
                "discovered_on": date.today().isoformat(),
                "enabled": "true",
            }
        )
    config.COMPANIES_CSV.parent.mkdir(parents=True, exist_ok=True)
    with config.COMPANIES_CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} boards, {sum(r['n_jobs_at_discovery'] for r in rows)} jobs -> {config.COMPANIES_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
