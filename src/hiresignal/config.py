"""Central configuration. Everything is overridable with env vars so the same code runs
locally, in GitHub Actions, and in the deployed app."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

DATA_DIR = Path(os.getenv("HIRESIGNAL_DATA_DIR", str(REPO_ROOT / "data")))
LAKE_DIR = DATA_DIR / "lake"
RAW_DIR = LAKE_DIR / "raw"
SILVER_DIR = LAKE_DIR / "silver"
WAREHOUSE_PATH = Path(os.getenv("HIRESIGNAL_WAREHOUSE", str(DATA_DIR / "warehouse" / "hiresignal.duckdb")))
# A copy saved by `hiresignal snapshot` before a change, so the next build can be compared with it on the same queries.
BASELINE_WAREHOUSE_PATH = WAREHOUSE_PATH.with_name("baseline.duckdb")
ARTIFACTS_DIR = DATA_DIR / "artifacts"  # trained models, eval outputs, embeddings

COMPANIES_CSV = REPO_ROOT / "transform" / "seeds" / "companies.csv"
TAXONOMY_CSV = REPO_ROOT / "transform" / "seeds" / "skill_taxonomy.csv"
DBT_DIR = REPO_ROOT / "transform"
REPORTS_DIR = REPO_ROOT / "reports"

# A descriptive, generic UA: identifies the bot without leaking anyone's personal details.
USER_AGENT = os.getenv(
    "HIRESIGNAL_USER_AGENT",
    "HireSignal/0.1 (open-source job-market research bot; respects robots & rate limits)",
)
HTTP_TIMEOUT_S = float(os.getenv("HIRESIGNAL_HTTP_TIMEOUT", "30"))
MAX_WORKERS = int(os.getenv("HIRESIGNAL_MAX_WORKERS", "8"))

# Bump when enrichment logic changes -> every posting version is re-enriched (reproducibility).
EXTRACTOR_VERSION = "2026.11.28-2"

# Optional LLM (any OpenAI-compatible endpoint: Gemini, Groq, Ollama, OpenRouter, ...)
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")

# Optional Hugging Face dataset repo used as the free, public, versioned data lake.
HF_DATASET_REPO = os.getenv("HF_DATASET_REPO", "")
HF_TOKEN = os.getenv("HF_TOKEN", "")
# Where to *read* the published build from. It is public, so a fresh clone or a deployed app needs no settings at all;
# writing still needs both HF_DATASET_REPO and HF_TOKEN.
HF_READ_REPO = HF_DATASET_REPO or "Devamm12/hiresignal"
