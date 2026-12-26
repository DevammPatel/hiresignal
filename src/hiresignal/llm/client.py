"""Provider-agnostic LLM client over the OpenAI-compatible Chat Completions protocol.

One small client covers every free option, so no vendor SDK is needed:
    Google Gemini  LLM_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai/
    Groq           LLM_BASE_URL=https://api.groq.com/openai/v1
    OpenRouter     LLM_BASE_URL=https://openrouter.ai/api/v1          (has free models)
    Ollama (local) LLM_BASE_URL=http://localhost:11434/v1              (no key, fully offline)
Free-tier model names and rate limits change often; set LLM_MODEL to whatever the provider lists.
"""

from __future__ import annotations

import json
import logging
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from hiresignal import config

T = TypeVar("T", bound=BaseModel)
log = logging.getLogger(__name__)


class LLMNotConfigured(RuntimeError):
    pass


class LLMClient:
    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None,
                 min_interval_s: float = 4.0, attempts: int = 4, timeout_s: float = 90):
        self.base_url = (base_url or config.LLM_BASE_URL).rstrip("/")
        self.api_key = api_key or config.LLM_API_KEY
        self.model = model or config.LLM_MODEL
        self.min_interval_s = min_interval_s  # stay under free-tier requests-per-minute caps
        self.attempts = attempts  # batch jobs can wait out a rate limit; someone looking at a page can't
        self.timeout_s = timeout_s
        self._last = 0.0
        self.usage = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "latency_s": 0.0}

    @property
    def available(self) -> bool:
        return bool(self.base_url and self.model)

    def chat(self, messages: list[dict], json_mode: bool = False, temperature: float = 0.0,
             max_tokens: int = 1200) -> str:
        if not self.available:
            raise LLMNotConfigured("Set LLM_BASE_URL and LLM_MODEL (and LLM_API_KEY) to enable LLM features.")
        wait = self.min_interval_s - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        body = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if self.model.startswith(("gemini-3", "openai/gpt-oss")) and "lite" not in self.model:
            body["reasoning_effort"] = "low"  # these think at length by default (the lite ones don't); our tasks are short
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        t0 = time.time()
        for attempt in range(self.attempts):
            resp = httpx.post(f"{self.base_url}/chat/completions", json=body, headers=headers, timeout=self.timeout_s)
            if resp.status_code not in (429, 500, 502, 503) or attempt == self.attempts - 1:
                break
            time.sleep(2 ** attempt * 5)  # free tiers 429 a lot; back off generously
        self._last = time.time()
        resp.raise_for_status()
        data = resp.json()
        u = data.get("usage") or {}
        self.usage["calls"] += 1
        self.usage["prompt_tokens"] += u.get("prompt_tokens", 0)
        self.usage["completion_tokens"] += u.get("completion_tokens", 0)
        self.usage["latency_s"] += time.time() - t0
        return data["choices"][0]["message"].get("content") or ""

    def structured(self, messages: list[dict], schema: type[T], retries: int = 1) -> T:
        """JSON-mode call validated by Pydantic; on a validation error the model gets one chance to
        repair its own output (cheap and fixes most malformed responses)."""
        msgs = list(messages)
        for attempt in range(retries + 1):
            raw = self.chat(msgs, json_mode=True)
            try:
                return schema.model_validate(json.loads(_strip_fences(raw)))
            except (json.JSONDecodeError, ValidationError) as exc:
                if attempt == retries:
                    raise
                msgs += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"That JSON was invalid: {str(exc)[:500]}. Return corrected JSON only."}]
        raise RuntimeError("unreachable")


def explain_failure(exc: httpx.HTTPError) -> str:
    """What went wrong, for the person on the page and for whoever set the key. Never includes the request itself."""
    status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
    log.warning("LLM call failed: %s", f"HTTP {status}" if status else type(exc).__name__)
    if status == 429:
        return "The free limit for questions is used up for now. Try again later, or use the SQL box below."
    if status in (400, 401, 403, 404):
        return f"The AI service turned the request down (error {status}). Its key or model name needs checking."
    if isinstance(exc, httpx.TimeoutException):
        return "The AI service took too long to answer. Try again in a minute, or use the SQL box below."
    return (f"The AI service isn't answering right now ({f'error {status}' if status else 'no connection'}). "
            "Try again in a minute, or use the SQL box below.")


def _strip_fences(s: str) -> str:
    s = s.strip()
    if s.startswith("```"):
        s = s.split("\n", 1)[1] if "\n" in s else s
        s = s.rsplit("```", 1)[0]
    return s.strip()
