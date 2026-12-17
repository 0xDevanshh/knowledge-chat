"""LLM rate limits and quota errors: the Groq wrapper turns them into
LLMRateLimitError, and /chat answers 503 with a clear message. The Groq
client is always a fake; no test reaches the real service."""

import logging
import uuid

import groq
import httpx
import pytest

from app.services import llm
from app.services import query_understanding
from app.services.llm import LLMRateLimitError
from tests.test_chat import headers, pipeline, send  # noqa: F401 (fixture)

ALICE = str(uuid.uuid4())
SECRET_BODY = {
    "error": {
        "message": "Rate limit reached for model in organization org_SECRET123 on requests per day: Limit 100, Used 100",
        "type": "requests",
        "code": "rate_limit_exceeded",
    }
}
LIMIT_MESSAGE = "The AI service has reached its usage limit. Please try again later."


def _status_error(cls, status: int, body: dict, retry_after: str | None = None):
    hdrs = {"retry-after": retry_after} if retry_after is not None else {}
    response = httpx.Response(status, headers=hdrs, request=httpx.Request("POST", "https://api.groq.com/x"))
    return cls(str(body), response=response, body=body)


class FakeClient:
    """Stands in for the Groq client: every create() raises `error`."""

    def __init__(self, error: Exception):
        self.error = error
        self.calls = 0
        self.chat = self
        self.completions = self

    def create(self, **_kwargs):
        self.calls += 1
        raise self.error


@pytest.fixture()
def fake_groq(monkeypatch):
    def install(error: Exception) -> FakeClient:
        client = FakeClient(error)
        monkeypatch.setattr(llm, "_client", client)
        return client

    return install


# --- the wrapper -------------------------------------------------------------


def test_429_becomes_rate_limit_error_with_retry_after(fake_groq):
    fake_groq(_status_error(groq.RateLimitError, 429, SECRET_BODY, retry_after="864"))
    with pytest.raises(LLMRateLimitError) as info:
        llm.chat_completion("system", "user")
    assert info.value.retry_after == 864
    assert "org_SECRET123" not in str(info.value)
    assert info.value.__cause__ is None and info.value.__suppress_context__


def test_fractional_retry_after_rounds_up(fake_groq):
    fake_groq(_status_error(groq.RateLimitError, 429, SECRET_BODY, retry_after="2.3"))
    with pytest.raises(LLMRateLimitError) as info:
        llm.chat_completion("system", "user")
    assert info.value.retry_after == 3


@pytest.mark.parametrize("value", [None, "soon", "-5"])
def test_missing_or_bad_retry_after_is_none(fake_groq, value):
    fake_groq(_status_error(groq.RateLimitError, 429, SECRET_BODY, retry_after=value))
    with pytest.raises(LLMRateLimitError) as info:
        llm.chat_completion("system", "user")
    assert info.value.retry_after is None


def test_quota_error_code_on_other_status_is_rate_limit(fake_groq):
    body = {"error": {"message": "quota", "code": "insufficient_quota"}}
    fake_groq(_status_error(groq.APIStatusError, 403, body))
    with pytest.raises(LLMRateLimitError):
        llm.chat_completion("system", "user")


def test_other_api_errors_pass_through(fake_groq):
    error = _status_error(groq.InternalServerError, 500, {"error": {"message": "boom", "code": "server_error"}})
    fake_groq(error)
    with pytest.raises(groq.InternalServerError):
        llm.chat_completion("system", "user")


# --- /chat --------------------------------------------------------------------


def test_chat_returns_503_with_retry_after(client, pipeline):
    pipeline.error = LLMRateLimitError(retry_after=864)
    resp = send(client, ALICE, "how much water?")
    assert resp.status_code == 503
    assert resp.json() == {"detail": LIMIT_MESSAGE}
    assert resp.headers["retry-after"] == "864"
    # Nothing is saved for a failed request.
    assert client.get("/conversations", headers=headers(ALICE)).json() == []


def test_chat_503_without_retry_after_header(client, pipeline):
    pipeline.error = LLMRateLimitError()
    resp = send(client, ALICE, "how much water?")
    assert resp.status_code == 503
    assert resp.json() == {"detail": LIMIT_MESSAGE}
    assert "retry-after" not in resp.headers


def test_other_pipeline_errors_are_not_reported_as_rate_limits(client, pipeline):
    from fastapi.testclient import TestClient

    from app.main import app

    pipeline.error = RuntimeError("boom")
    with TestClient(app, raise_server_exceptions=False) as c:
        resp = send(c, ALICE, "how much water?")
    assert resp.status_code == 500


def test_real_graph_rate_limit_returns_503_and_hides_body(client, fake_groq, monkeypatch, caplog):
    """End to end: the first LLM call in the graph (refine) hits a 429 from
    the fake Groq client; LangGraph must let the error through unchanged."""
    groq_client = fake_groq(_status_error(groq.RateLimitError, 429, SECRET_BODY, retry_after="60"))
    monkeypatch.setattr(query_understanding, "chat_completion", llm.chat_completion)

    with caplog.at_level(logging.DEBUG):
        resp = send(client, ALICE, "how much protein do I need?")

    assert groq_client.calls == 1
    assert resp.status_code == 503
    assert resp.json() == {"detail": LIMIT_MESSAGE}
    assert resp.headers["retry-after"] == "60"
    logged = "\n".join(r.getMessage() for r in caplog.records)
    assert "rate limit or quota reached" in logged
    assert "org_SECRET123" not in logged
    assert not any(r.exc_info for r in caplog.records if r.levelno >= logging.ERROR)
