"""DB round trips and timing for /chat. The pipeline is a fake (no LLM)."""

import importlib
import logging
import threading
import uuid
from contextvars import copy_context

import pytest
from sqlalchemy import event

from app.core import timing
from app.db.models import ChatMessageRecord, Conversation
from app.db.session import SessionLocal, engine
from tests.test_chat import headers, pipeline, send  # noqa: F401 (fixture)

ALICE = str(uuid.uuid4())
BOB = str(uuid.uuid4())


@pytest.fixture()
def statements():
    seen: list[str] = []

    def record(_conn, _cursor, statement, *_args):
        seen.append(" ".join(statement.split()).split(" ", 1)[0].upper())

    event.listen(engine, "after_cursor_execute", record)
    yield seen
    event.remove(engine, "after_cursor_execute", record)


def test_new_chat_uses_two_statements(client, pipeline, statements):
    resp = send(client, ALICE, "How much water?")
    assert resp.status_code == 200
    assert statements == ["INSERT", "INSERT"]  # conversation, then both messages


def test_follow_up_uses_three_statements(client, pipeline, statements):
    conversation_id = send(client, ALICE, "How much water?").json()["conversation_id"]
    statements.clear()
    resp = send(client, ALICE, "And protein?", conversation_id=conversation_id)
    assert resp.status_code == 200
    # history (+ownership), touch conversation (+re-check), both messages
    assert statements == ["SELECT", "UPDATE", "INSERT"]


def test_saved_exchange_is_complete_and_ordered(client, pipeline):
    first = send(client, ALICE, "How much water?").json()
    second = send(client, ALICE, "And protein?", conversation_id=first["conversation_id"]).json()
    assert second["conversation_title"] == first["conversation_title"] == "How much water?"

    detail = client.get(f"/conversations/{first['conversation_id']}", headers=headers(ALICE)).json()
    assert [(m["role"], m["content"]) for m in detail["messages"]] == [
        ("user", "How much water?"), ("assistant", "Answer 1"),
        ("user", "And protein?"), ("assistant", "Answer 2"),
    ]
    assistant = detail["messages"][3]
    assert assistant["id"] == second["message_id"]
    assert assistant["answered_by"] == "faq" and assistant["confidence"] == 0.8
    assert assistant["sources"] == ["nutrition.json"] and assistant["followup_suggestions"] == ["Tell me more"]
    assert detail["messages"][0]["answered_by"] is None and detail["messages"][0]["confidence"] is None
    # The follow-up moved the chat's updated_at forward.
    summary = client.get("/conversations", headers=headers(ALICE)).json()[0]
    assert summary["updated_at"] == detail["updated_at"] > detail["created_at"]
    # The pipeline saw the saved history, oldest first.
    assert pipeline.calls[1]["history"] == [
        {"role": "user", "content": "How much water?"}, {"role": "assistant", "content": "Answer 1"},
    ]


def test_history_is_limited_to_last_ten(client, pipeline):
    conversation_id = send(client, ALICE, "m0").json()["conversation_id"]
    for i in range(1, 7):
        send(client, ALICE, f"m{i}", conversation_id=conversation_id)
    history = pipeline.calls[-1]["history"]
    assert len(history) == 10
    assert history[0] == {"role": "user", "content": "m1"}
    assert history[-1] == {"role": "assistant", "content": "Answer 6"}


def test_other_users_follow_up_is_404_without_saving(client, pipeline):
    conversation_id = send(client, ALICE, "mine").json()["conversation_id"]
    resp = send(client, BOB, "sneaky", conversation_id=conversation_id)
    assert resp.status_code == 404
    assert len(pipeline.calls) == 1
    detail = client.get(f"/conversations/{conversation_id}", headers=headers(ALICE)).json()
    assert len(detail["messages"]) == 2


def test_empty_conversation_still_accepts_messages(client, pipeline):
    """No endpoint creates an empty chat today, but one must not 404."""
    db = SessionLocal()
    try:
        conversation = Conversation(user_id=ALICE, title="Empty")
        db.add(conversation)
        db.commit()
        conversation_id = conversation.id
    finally:
        db.close()
    resp = send(client, ALICE, "first", conversation_id=conversation_id)
    assert resp.status_code == 200
    assert resp.json()["conversation_title"] == "Empty"
    assert pipeline.calls[0]["history"] == []


def test_deleted_while_answering_rolls_back(client, pipeline):
    conversation_id = send(client, ALICE, "q").json()["conversation_id"]

    def delete_then_answer(db, user_id, message, history=None):
        other = SessionLocal()
        try:
            other.delete(other.get(Conversation, conversation_id))
            other.commit()
        finally:
            other.close()
        pipeline.calls.append({"message": message})
        from app.services.pipeline import ChatResult
        return ChatResult(answer="late", confidence=None, escalated=False)

    from app.api.routes import chat as chat_route
    chat_route.handle_message = delete_then_answer
    try:
        resp = send(client, ALICE, "again", conversation_id=conversation_id)
    finally:
        chat_route.handle_message = pipeline
    assert resp.status_code == 404
    db = SessionLocal()
    try:
        assert db.query(ChatMessageRecord).filter_by(conversation_id=conversation_id).count() == 0
    finally:
        db.close()


# --- timing helper -------------------------------------------------------------


def test_timing_is_a_no_op_without_a_request():
    with timing.timed("db"):
        pass
    timing.count("db_queries")  # nothing to add to; must not raise


def test_timing_buckets_shared_with_threads_that_copy_context():
    with timing.request_timer() as buckets:
        def work():
            with timing.timed("cache_lookup"):
                pass
            timing.count("db_queries", 2)

        ctx = copy_context()
        t = threading.Thread(target=ctx.run, args=(work,))
        t.start()
        t.join()
        timing.count("db_queries")
    assert buckets["db_queries"] == 3
    assert buckets["cache_lookup"] >= 0
    assert buckets["unused"] == 0


def test_cache_lookup_time_is_recorded():
    from app.services.cache import semantic_cache

    with timing.request_timer() as buckets:
        semantic_cache.lookup("how much water should i drink per day")
    assert buckets["cache_lookup"] > 0


# --- embedding warm-up -----------------------------------------------------------


def test_embedding_model_warmed_up_at_startup(monkeypatch, caplog):
    import app.main as main_module
    from app.services.vectorstore import chroma_client

    calls = []
    monkeypatch.setattr(chroma_client, "warm_up_embeddings", lambda: calls.append(1))
    try:
        with caplog.at_level(logging.INFO, logger="app.main"):
            importlib.reload(main_module)
        assert calls == [1]
        assert any("Embedding model loaded" in r.getMessage() for r in caplog.records)
    finally:
        monkeypatch.undo()
        importlib.reload(main_module)


def test_warm_up_failure_does_not_stop_startup(monkeypatch, caplog):
    import app.main as main_module
    from app.services.vectorstore import chroma_client

    def broken():
        raise RuntimeError("no model")

    monkeypatch.setattr(chroma_client, "warm_up_embeddings", broken)
    try:
        with caplog.at_level(logging.INFO, logger="app.main"):
            reloaded = importlib.reload(main_module)
        assert reloaded.app is not None
        assert any("warm-up failed" in r.getMessage() for r in caplog.records)
    finally:
        monkeypatch.undo()
        importlib.reload(main_module)


def test_warm_up_embeddings_runs():
    from app.services.vectorstore.chroma_client import warm_up_embeddings

    warm_up_embeddings()
