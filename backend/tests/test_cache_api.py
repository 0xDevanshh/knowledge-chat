"""Cache hits through the HTTP API: /chat response fields, the stored
`cached` column, saved chats, request logging, and the cache admin routes."""

import importlib
import logging
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text

from app.core.config import settings
from app.db.migrations import add_missing_columns
from app.services.cache import semantic_cache as cache
from app.services.cache.semantic_cache import CachedAnswer
from app.services.pipeline import ChatResult
from tests.test_chat import FakePipeline, headers, pipeline, send  # noqa: F401 (fixture)
from tests.test_pipeline_cache import fakes  # noqa: F401 (fixture)

ALICE = str(uuid.uuid4())

CACHED_RESULT = ChatResult(
    answer="About 2 litres a day.",
    confidence=0.91,
    escalated=False,
    answered_by="kb",
    sources=["nutrition.md"],
    followup_suggestions=["What about athletes?"],
    cached=True,
    cache_similarity=0.9634,
)


# --- /chat response ----------------------------------------------------------


def test_chat_response_reports_cache_hit(client, pipeline):
    pipeline.result = CACHED_RESULT
    body = send(client, ALICE, "how much water a day").json()
    assert body["cached"] is True
    assert body["cache_similarity"] == 0.9634
    assert body["answered_by"] == "kb"  # the original source, not "cache"
    assert body["confidence"] == 0.91


def test_chat_response_reports_cache_miss(client, pipeline):
    body = send(client, ALICE, "how much water a day").json()
    assert body["cached"] is False
    assert body["cache_similarity"] is None
    assert body["answered_by"] == "faq"


def test_end_to_end_second_request_is_cached(client, fakes):
    first = send(client, ALICE, "How much water do I need??").json()
    assert first["cached"] is False and first["answered_by"] == "faq"
    fakes.calls.clear()

    second = send(client, ALICE, "how much water do i need").json()
    assert second["cached"] is True
    assert second["cache_similarity"] >= 1 - settings.cache_distance_threshold
    assert second["answered_by"] == "faq"
    assert second["answer"] == first["answer"]
    assert fakes.calls == []  # no LLM call


# --- saved chats -------------------------------------------------------------


def test_cached_flag_saved_and_returned_in_conversation(client, pipeline):
    pipeline.result = CACHED_RESULT
    hit = send(client, ALICE, "how much water a day").json()
    pipeline.result = None
    send(client, ALICE, "and protein?", conversation_id=hit["conversation_id"])

    resp = client.get(f"/conversations/{hit['conversation_id']}", headers=headers(ALICE))
    assert resp.status_code == 200
    messages = resp.json()["messages"]
    assert [(m["role"], m["cached"]) for m in messages] == [
        ("user", False), ("assistant", True), ("user", False), ("assistant", False),
    ]
    assert messages[1]["answered_by"] == "kb"


def test_rows_with_null_cached_read_as_false(client, pipeline):
    from app.db.models import ChatMessageRecord
    from app.db.session import SessionLocal

    conversation_id = send(client, ALICE, "hi").json()["conversation_id"]
    db = SessionLocal()
    try:
        for m in db.query(ChatMessageRecord).filter_by(conversation_id=conversation_id):
            m.cached = None  # rows saved before the column existed
        db.commit()
    finally:
        db.close()
    messages = client.get(f"/conversations/{conversation_id}", headers=headers(ALICE)).json()["messages"]
    assert [m["cached"] for m in messages] == [False, False]


# --- request logging -----------------------------------------------------------


def test_request_log_has_cache_and_timings(client, pipeline, caplog):
    with caplog.at_level(logging.INFO, logger="app.api.routes.chat"):
        send(client, ALICE, "q1")
        pipeline.result = CACHED_RESULT
        send(client, ALICE, "q2")
    lines = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Chat timing:")]
    assert len(lines) == 2
    assert "cache=miss" in lines[0] and "cache=hit" in lines[1]
    for line in lines:
        fields = dict(part.split("=") for part in line.removeprefix("Chat timing: ").split())
        assert set(fields) == {"cache", "total_ms", "pipeline_ms", "cache_lookup_ms", "db_ms", "db_queries"}
        assert all(int(fields[k]) >= 0 for k in fields if k != "cache")
        assert int(fields["total_ms"]) >= int(fields["pipeline_ms"])


# --- migration -----------------------------------------------------------------


def test_migration_adds_cached_column(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'old.db'}")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE chat_messages (id VARCHAR(36) PRIMARY KEY, content TEXT)"))
        conn.execute(text("INSERT INTO chat_messages VALUES ('m1', 'hello')"))

    add_missing_columns(engine)
    add_missing_columns(engine)  # idempotent

    assert "cached" in {c["name"] for c in inspect(engine).get_columns("chat_messages")}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id, cached FROM chat_messages")).all() == [("m1", None)]


# --- cache admin routes ----------------------------------------------------------


def test_cache_stats(client):
    cache.store("how much water should i drink per day", CachedAnswer(answer="2 litres", answered_by="faq"))
    cache.lookup("how much water should i drink per day")  # hit
    cache.lookup("what are the stages of sleep")  # miss

    stats = client.get("/cache/stats").json()
    assert stats["enabled"] is True
    assert stats["entries"] == 1
    assert (stats["hits"], stats["misses"], stats["hit_rate"]) == (1, 1, 0.5)
    assert stats["distance_threshold"] == settings.cache_distance_threshold
    assert stats["ttl_seconds"] == settings.cache_ttl_seconds


def test_cache_stats_empty(client):
    stats = client.get("/cache/stats").json()
    assert (stats["entries"], stats["hits"], stats["misses"], stats["hit_rate"]) == (0, 0, 0, None)


def test_delete_cache_clears_entries(client):
    for q in ("how much water should i drink per day", "what are the stages of sleep"):
        cache.store(q, CachedAnswer(answer="x", answered_by="faq"))
    resp = client.delete("/cache")
    assert resp.status_code == 200
    assert resp.json() == {"cleared": 2}
    assert client.get("/cache/stats").json()["entries"] == 0
    assert client.delete("/cache").json() == {"cleared": 0}


def test_cache_routes_not_registered_when_kb_manager_disabled(monkeypatch):
    import app.main as main_module

    monkeypatch.setattr(settings, "enable_kb_manager", False)
    try:
        with TestClient(importlib.reload(main_module).app) as c:
            assert c.get("/cache/stats").status_code == 404
            assert c.delete("/cache").status_code in (404, 405)
            assert c.get("/health").status_code == 200
    finally:
        monkeypatch.undo()
        importlib.reload(main_module)
