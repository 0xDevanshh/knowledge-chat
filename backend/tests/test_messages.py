import uuid
from datetime import datetime, timedelta, timezone

import pytest

from app.db.models import ChatMessageRecord, Conversation, SupportTicket
from app.db.session import SessionLocal

ALICE = str(uuid.uuid4())
BOB = str(uuid.uuid4())


def headers(user_id: str) -> dict[str, str]:
    return {"X-User-Id": user_id}


def make_chat(user_id: str) -> dict[str, str]:
    """A conversation with one question and one answer; returns their ids."""
    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        c = Conversation(user_id=user_id, title="Water", created_at=now, updated_at=now)
        q = ChatMessageRecord(role="user", content="How much water?", created_at=now)
        a = ChatMessageRecord(role="assistant", content="About 2 litres.", created_at=now + timedelta(microseconds=1))
        c.messages.extend([q, a])
        db.add(c)
        db.commit()
        return {"conversation": c.id, "question": q.id, "answer": a.id}
    finally:
        db.close()


def set_feedback(client, user_id, message_id, value):
    return client.patch(f"/messages/{message_id}/feedback", json={"feedback": value}, headers=headers(user_id))


def saved_feedback(client, user_id, conversation_id):
    msgs = client.get(f"/conversations/{conversation_id}", headers=headers(user_id)).json()["messages"]
    return [m["feedback"] for m in msgs]


# --- PATCH /messages/{id}/feedback ------------------------------------------


def test_set_change_and_clear_feedback(client):
    ids = make_chat(ALICE)

    res = set_feedback(client, ALICE, ids["answer"], "up")
    assert res.status_code == 200
    body = res.json()
    assert body["id"] == ids["answer"]
    assert body["role"] == "assistant"
    assert body["feedback"] == "up"
    assert saved_feedback(client, ALICE, ids["conversation"]) == [None, "up"]

    assert set_feedback(client, ALICE, ids["answer"], "down").json()["feedback"] == "down"
    assert saved_feedback(client, ALICE, ids["conversation"]) == [None, "down"]

    assert set_feedback(client, ALICE, ids["answer"], None).json()["feedback"] is None
    assert saved_feedback(client, ALICE, ids["conversation"]) == [None, None]


def test_feedback_does_not_reorder_conversations(client):
    ids = make_chat(ALICE)
    before = client.get("/conversations", headers=headers(ALICE)).json()[0]["updated_at"]
    set_feedback(client, ALICE, ids["answer"], "up")
    assert client.get("/conversations", headers=headers(ALICE)).json()[0]["updated_at"] == before


def test_feedback_on_user_message_is_404(client):
    ids = make_chat(ALICE)
    assert set_feedback(client, ALICE, ids["question"], "up").status_code == 404
    assert saved_feedback(client, ALICE, ids["conversation"]) == [None, None]


def test_feedback_on_other_users_message_is_404(client):
    ids = make_chat(BOB)
    assert set_feedback(client, ALICE, ids["answer"], "down").status_code == 404
    assert saved_feedback(client, BOB, ids["conversation"]) == [None, None]


def test_feedback_on_unknown_message_is_404(client):
    assert set_feedback(client, ALICE, str(uuid.uuid4()), "up").status_code == 404


@pytest.mark.parametrize("body", [{}, {"feedback": "meh"}, {"feedback": 1}])
def test_feedback_body_is_validated(client, body):
    ids = make_chat(ALICE)
    res = client.patch(f"/messages/{ids['answer']}/feedback", json=body, headers=headers(ALICE))
    assert res.status_code == 422


@pytest.mark.parametrize("h", [{}, {"X-User-Id": "nope"}])
def test_feedback_requires_valid_user_id(client, h):
    ids = make_chat(ALICE)
    res = client.patch(f"/messages/{ids['answer']}/feedback", json={"feedback": "up"}, headers=h)
    assert res.status_code == 400


# --- POST /chat/feedback/ticket ------------------------------------------------


def only_ticket() -> SupportTicket:
    db = SessionLocal()
    try:
        tickets = db.query(SupportTicket).all()
        assert len(tickets) == 1
        return tickets[0]
    finally:
        db.close()


def test_ticket_with_message_id_is_linked(client):
    ids = make_chat(ALICE)
    res = client.post(
        "/chat/feedback/ticket",
        json={
            "query": "How much water?",
            "draft_answer": "About 2 litres.",
            "message_id": ids["answer"],
            "comment": "  It ignored my training load.  ",
        },
        headers=headers(ALICE),
    )
    assert res.status_code == 200
    body = res.json()
    assert body["support_email"] and body["support_phone"]

    ticket = only_ticket()
    assert str(ticket.id) == body["ticket_id"]
    assert ticket.user_id == ALICE
    assert ticket.message_id == ids["answer"]
    assert ticket.query == "How much water?"
    assert ticket.draft_answer == "About 2 litres."
    assert ticket.user_comment == "It ignored my training load."
    assert ticket.escalation_reason == "user_feedback_negative"


def test_ticket_without_message_id_or_comment(client):
    res = client.post("/chat/feedback/ticket", json={"query": "Help"}, headers=headers(ALICE))
    assert res.status_code == 200
    ticket = only_ticket()
    assert ticket.message_id is None
    assert ticket.user_comment is None


def test_ticket_with_other_users_message_is_404(client):
    ids = make_chat(BOB)
    res = client.post(
        "/chat/feedback/ticket", json={"query": "q", "message_id": ids["answer"]}, headers=headers(ALICE)
    )
    assert res.status_code == 404
    db = SessionLocal()
    try:
        assert db.query(SupportTicket).count() == 0
    finally:
        db.close()


def test_ticket_with_user_message_id_is_404(client):
    ids = make_chat(ALICE)
    res = client.post(
        "/chat/feedback/ticket", json={"query": "q", "message_id": ids["question"]}, headers=headers(ALICE)
    )
    assert res.status_code == 404


def test_ticket_body_user_id_still_works_without_header(client):
    res = client.post("/chat/feedback/ticket", json={"user_id": "legacy-client", "query": "Help"})
    assert res.status_code == 200
    assert only_ticket().user_id == "legacy-client"


def test_ticket_header_wins_over_body_user_id(client):
    res = client.post(
        "/chat/feedback/ticket", json={"user_id": "legacy-client", "query": "Help"}, headers=headers(ALICE)
    )
    assert res.status_code == 200
    assert only_ticket().user_id == ALICE


def test_ticket_needs_some_user_id(client):
    assert client.post("/chat/feedback/ticket", json={"query": "Help"}).status_code == 400
    assert client.post("/chat/feedback/ticket", json={"query": "Help"}, headers={"X-User-Id": "bad"}).status_code == 400


def test_ticket_comment_is_capped(client):
    res = client.post(
        "/chat/feedback/ticket", json={"query": "q", "comment": "x" * 2001}, headers=headers(ALICE)
    )
    assert res.status_code == 422
