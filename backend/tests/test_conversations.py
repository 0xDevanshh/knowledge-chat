import json
import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import ChatMessageRecord, Conversation
from app.db.session import SessionLocal

ALICE = str(uuid.uuid4())
BOB = str(uuid.uuid4())


def headers(user_id: str) -> dict[str, str]:
    return {"X-User-Id": user_id}


def make_conversation(user_id: str, title: str, *, minutes_ago: int = 0, messages: list[dict] | None = None) -> str:
    when = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
    db = SessionLocal()
    try:
        c = Conversation(user_id=user_id, title=title, created_at=when, updated_at=when)
        for i, m in enumerate(messages or []):
            c.messages.append(
                ChatMessageRecord(
                    role=m["role"],
                    content=m["content"],
                    answered_by=m.get("answered_by"),
                    confidence=m.get("confidence"),
                    escalated=m.get("escalated", False),
                    sources_json=json.dumps(m.get("sources", [])),
                    followups_json=json.dumps(m.get("followups", [])),
                    created_at=when + timedelta(microseconds=i),
                )
            )
        db.add(c)
        db.commit()
        return c.id
    finally:
        db.close()


def message_count(conversation_id: str) -> int:
    db = SessionLocal()
    try:
        return db.query(ChatMessageRecord).filter_by(conversation_id=conversation_id).count()
    finally:
        db.close()


# --- X-User-Id -----------------------------------------------------------


@pytest.mark.parametrize("bad", [None, "", "not-a-uuid", "1234"])
def test_user_id_header_is_required_and_must_be_uuid(client, bad):
    h = {} if bad is None else {"X-User-Id": bad}
    cid = make_conversation(ALICE, "Hello")
    assert client.get("/conversations", headers=h).status_code == 400
    assert client.get(f"/conversations/{cid}", headers=h).status_code == 400
    assert client.patch(f"/conversations/{cid}", json={"title": "x"}, headers=h).status_code == 400
    assert client.delete(f"/conversations/{cid}", headers=h).status_code == 400


def test_user_id_is_case_insensitive(client):
    make_conversation(ALICE, "Hello")
    res = client.get("/conversations", headers=headers(ALICE.upper()))
    assert [c["title"] for c in res.json()] == ["Hello"]


# --- GET /conversations ---------------------------------------------------


def test_list_is_empty_for_new_user(client):
    res = client.get("/conversations", headers=headers(ALICE))
    assert res.status_code == 200
    assert res.json() == []


def test_list_returns_own_conversations_newest_first(client):
    make_conversation(ALICE, "Oldest", minutes_ago=30)
    make_conversation(ALICE, "Newest", minutes_ago=1)
    make_conversation(ALICE, "Middle", minutes_ago=10)
    make_conversation(BOB, "Bob's chat")

    res = client.get("/conversations", headers=headers(ALICE))
    assert res.status_code == 200
    body = res.json()
    assert [c["title"] for c in body] == ["Newest", "Middle", "Oldest"]
    assert set(body[0]) == {"id", "title", "updated_at"}
    # Timestamps are timezone-aware UTC
    assert datetime.fromisoformat(body[0]["updated_at"]).utcoffset() == timedelta(0)


def test_list_is_capped_at_100(client):
    for i in range(105):
        make_conversation(ALICE, f"Chat {i}", minutes_ago=i)
    body = client.get("/conversations", headers=headers(ALICE)).json()
    assert len(body) == 100
    assert body[0]["title"] == "Chat 0"
    assert body[-1]["title"] == "Chat 99"


# --- GET /conversations/{id} ---------------------------------------------


def test_get_returns_conversation_with_messages_in_order(client):
    cid = make_conversation(
        ALICE,
        "Sleep",
        messages=[
            {"role": "user", "content": "What are the stages of sleep?"},
            {
                "role": "assistant",
                "content": "There are four stages.",
                "answered_by": "kb",
                "confidence": 0.9,
                "sources": ["sleep-and-recovery.pdf"],
                "followups": ["How much deep sleep do I need?"],
            },
            {"role": "user", "content": "How do I file taxes?"},
            {"role": "assistant", "content": "I can't help with that.", "escalated": True},
        ],
    )

    res = client.get(f"/conversations/{cid}", headers=headers(ALICE))
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == cid
    assert body["title"] == "Sleep"
    msgs = body["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant"]
    assert msgs[0]["content"] == "What are the stages of sleep?"
    assert msgs[1]["answered_by"] == "kb"
    assert msgs[1]["confidence"] == 0.9
    assert msgs[1]["sources"] == ["sleep-and-recovery.pdf"]
    assert msgs[1]["followup_suggestions"] == ["How much deep sleep do I need?"]
    assert msgs[1]["escalated"] is False
    assert msgs[1]["support_email"] is None
    assert msgs[1]["feedback"] is None
    assert msgs[3]["escalated"] is True
    assert msgs[3]["support_email"]
    assert msgs[3]["support_phone"]


def test_get_unknown_conversation_is_404(client):
    res = client.get(f"/conversations/{uuid.uuid4()}", headers=headers(ALICE))
    assert res.status_code == 404


def test_get_other_users_conversation_is_404(client):
    cid = make_conversation(BOB, "Bob's chat")
    res = client.get(f"/conversations/{cid}", headers=headers(ALICE))
    assert res.status_code == 404
    assert res.json()["detail"] == "Conversation not found."


# --- PATCH /conversations/{id} --------------------------------------------


def test_rename_updates_title_without_reordering(client):
    old = make_conversation(ALICE, "Old", minutes_ago=10)
    make_conversation(ALICE, "New", minutes_ago=1)
    before = client.get("/conversations", headers=headers(ALICE)).json()

    res = client.patch(f"/conversations/{old}", json={"title": "  Renamed  "}, headers=headers(ALICE))
    assert res.status_code == 200
    assert res.json()["title"] == "Renamed"

    after = client.get("/conversations", headers=headers(ALICE)).json()
    assert [c["id"] for c in after] == [c["id"] for c in before]
    assert after[1]["title"] == "Renamed"
    assert after[1]["updated_at"] == before[1]["updated_at"]


@pytest.mark.parametrize("title", ["", "   ", "x" * 101])
def test_rename_rejects_invalid_titles(client, title):
    cid = make_conversation(ALICE, "Keep me")
    res = client.patch(f"/conversations/{cid}", json={"title": title}, headers=headers(ALICE))
    assert res.status_code == 422
    assert client.get(f"/conversations/{cid}", headers=headers(ALICE)).json()["title"] == "Keep me"


def test_rename_accepts_100_characters(client):
    cid = make_conversation(ALICE, "Short")
    res = client.patch(f"/conversations/{cid}", json={"title": "y" * 100}, headers=headers(ALICE))
    assert res.status_code == 200
    assert res.json()["title"] == "y" * 100


def test_rename_other_users_conversation_is_404(client):
    cid = make_conversation(BOB, "Bob's chat")
    res = client.patch(f"/conversations/{cid}", json={"title": "Hijacked"}, headers=headers(ALICE))
    assert res.status_code == 404
    assert client.get(f"/conversations/{cid}", headers=headers(BOB)).json()["title"] == "Bob's chat"


# --- DELETE /conversations/{id} -------------------------------------------


def test_delete_removes_conversation_and_messages(client):
    cid = make_conversation(
        ALICE,
        "Doomed",
        messages=[{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}],
    )
    keep = make_conversation(ALICE, "Keep")
    assert message_count(cid) == 2

    res = client.delete(f"/conversations/{cid}", headers=headers(ALICE))
    assert res.status_code == 204
    assert res.content == b""

    assert client.get(f"/conversations/{cid}", headers=headers(ALICE)).status_code == 404
    assert [c["id"] for c in client.get("/conversations", headers=headers(ALICE)).json()] == [keep]
    assert message_count(cid) == 0


def test_delete_twice_is_404(client):
    cid = make_conversation(ALICE, "Once")
    assert client.delete(f"/conversations/{cid}", headers=headers(ALICE)).status_code == 204
    assert client.delete(f"/conversations/{cid}", headers=headers(ALICE)).status_code == 404


def test_delete_other_users_conversation_is_404(client):
    cid = make_conversation(BOB, "Bob's chat", messages=[{"role": "user", "content": "hi"}])
    res = client.delete(f"/conversations/{cid}", headers=headers(ALICE))
    assert res.status_code == 404
    assert client.get(f"/conversations/{cid}", headers=headers(BOB)).status_code == 200
    assert message_count(cid) == 1
