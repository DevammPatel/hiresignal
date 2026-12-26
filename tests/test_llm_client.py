import httpx
import pytest

from hiresignal.llm.client import LLMClient, explain_failure


@pytest.mark.parametrize(("model", "effort"), [
    ("gemini-3.8-flash", "low"), ("openai/gpt-oss-120b", "low"), ("gemini-3.5-flash-lite", None), ("qwen2.5:7b", None)])
def test_only_models_that_think_at_length_are_told_to_think_less(monkeypatch, model, effort):
    sent = {}

    def post(url, json, **_):
        sent.update(json)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    assert LLMClient("http://llm.test", "k", model, min_interval_s=0).chat([]) == "ok"
    assert sent.get("reasoning_effort") == effort


def test_failures_are_logged_without_the_key(monkeypatch, caplog):
    monkeypatch.setattr(httpx, "post", lambda url, headers, **_: httpx.Response(
        503, request=httpx.Request("POST", url, headers=headers)))
    with pytest.raises(httpx.HTTPStatusError) as e:
        LLMClient("http://llm.test", "secret-key", "m", min_interval_s=0, attempts=1).chat([])
    assert "error 503" in explain_failure(e.value)
    assert "HTTP 503" in caplog.text and "secret-key" not in caplog.text
