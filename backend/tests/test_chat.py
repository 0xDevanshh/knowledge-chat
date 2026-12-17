import uuid

import pytest

from app.api.routes import chat as chat_route
from app.api.routes.chat import make_title
from app.services.pipeline import ChatResult

ALICE = str(uuid.uuid4())
BOB = str(uuid.uuid4())


def headers(user_id: str) -> dict[str, str]:
    return {"X-User-Id": user_id}


class FakePipeline:
    """Stands in for handle_message so no LLM or vector store is touched.
    Records what it was called with; answers 'Answer N'."""

    def __init__(self):
        self.calls: list[dict] = []
        self.result: ChatResult | None = None
        self.error: Exception | None = None

    def __call__(self, db, user_id, message, history=None):
        self.calls.append({"user_id": user_id, "message": message, "history": list(history or [])})
        if self.error:
            raise self.error
        if self.result:
            return self.result
        return ChatResult(
            answer=f"Answer {len(self.calls)}",
            confidence=0.8,
            escalated=False,
            answered_by="faq",
            sources=["nutrition.json"],
            followup_suggestions=["Tell me more"],
        )


@pytest.fixture()
def pipeline(monkeypatch):
    fake = FakePipeline()
    monkeypatch.setattr(chat_route, "handle_message", fake)
    return fake


def send(client, user_id, message, conversation_id=None, **extra):
    body = {"message": message, **extra}
    if conversation_id:
        body["conversation_id"] = conversation_id
    return client.post("/chat", json=body, headers=headers(user_id))


# --- titles ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("message", "title"),
    [
        ("How much water?", "How much water?"),
        ("  How   much\n water?  ", "How much water?"),
        ("x" * 40, "x" * 40),
        (
            "How much water should I drink every day when I exercise?",
            "How much water should I drink every day…",
        ),
        ("a" * 60, "a" * 40 + "…"),
        ("   ", "New chat"),
    ],
)
def test_make_title(message, title):
    assert make_title(message) == title


def test_title_cuts_on_word_boundary_and_stays_short():
    title = make_title("What are the different stages of sleep and how long does each one last?")
    assert title.endswith("…")
    assert len(title) <= 41
    assert "What are the different stages of sleep and how".startswith(title[:-1])


# --- X-User-Id ---------------------------------------------------------------


@pytest.mark.parametrize("h", [{}, {"X-User-Id": "nope"}])
def test_chat_requires_valid_user_id_header(client, pipeline, h):
    res = client.post("/chat", json={"message": "hi"}, headers=h)
    assert res.status_code == 400
    assert pipeline.calls == []


def test_body_user_id_is_ignored(client, pipeline):
    res = client.post("/chat", json={"message": "hi", "user_id": "someone-else"}, headers=headers(ALICE))
    assert res.status_code == 200
    assert pipeline.calls[0]["user_id"] == ALICE
    assert client.get("/conversations", headers=headers(ALICE)).json()[0]["id"] == res.json()["conversation_id"]


# --- new conversation ------------------------------------------------------


def test_first_message_creates_conversation_and_saves_both_messages(client, pipeline):
    res = send(client, ALICE, "How much water should I drink every day when I exercise?")
    assert res.status_code == 200
    body = res.json()
    assert body["answer"] == "Answer 1"
    assert body["answered_by"] == "faq"
    assert body["sources"] == ["nutrition.json"]
    assert body["followup_suggestions"] == ["Tell me more"]
    assert body["conversation_title"] == "How much water should I drink every day…"
    cid = body["conversation_id"]

    listing = client.get("/conversations", headers=headers(ALICE)).json()
    assert [c["id"] for c in listing] == [cid]
    assert listing[0]["title"] == body["conversation_title"]

    detail = client.get(f"/conversations/{cid}", headers=headers(ALICE)).json()
    user_msg, bot_msg = detail["messages"]
    assert user_msg["role"] == "user"
    assert user_msg["content"] == "How much water should I drink every day when I exercise?"
    assert bot_msg["id"] == body["message_id"]
    assert bot_msg["role"] == "assistant"
    assert bot_msg["content"] == "Answer 1"
    assert bot_msg["answered_by"] == "faq"
    assert bot_msg["confidence"] == 0.8
    assert bot_msg["escalated"] is False
    assert bot_msg["sources"] == ["nutrition.json"]
    assert bot_msg["followup_suggestions"] == ["Tell me more"]
    assert bot_msg["feedback"] is None


def test_new_conversation_uses_request_history_for_compatibility(client, pipeline):
    history = [{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"}]
    assert send(client, ALICE, "hi", history=history).status_code == 200
    assert pipeline.calls[0]["history"] == history


def test_escalated_answer_is_saved_with_metadata(client, pipeline):
    pipeline.result = ChatResult(answer="Contact support.", confidence=0.1, escalated=True, answered_by=None)
    body = send(client, ALICE, "How do I file my taxes?").json()
    assert body["escalated"] is True
    assert body["support_email"]

    bot_msg = client.get(f"/conversations/{body['conversation_id']}", headers=headers(ALICE)).json()["messages"][1]
    assert bot_msg["escalated"] is True
    assert bot_msg["answered_by"] is None
    assert bot_msg["support_email"] == body["support_email"]
    assert bot_msg["support_phone"] == body["support_phone"]


# --- existing conversation -------------------------------------------------


def test_follow_up_appends_and_uses_db_history_over_request_history(client, pipeline):
    cid = send(client, ALICE, "first question").json()["conversation_id"]

    res = send(
        client, ALICE, "second question", conversation_id=cid,
        history=[{"role": "user", "content": "IGNORED"}],
    )
    assert res.status_code == 200
    body = res.json()
    assert body["conversation_id"] == cid
    assert body["conversation_title"] == "first question"
    assert pipeline.calls[1]["history"] == [
        {"role": "user", "content": "first question"},
        {"role": "assistant", "content": "Answer 1"},
    ]

    msgs = client.get(f"/conversations/{cid}", headers=headers(ALICE)).json()["messages"]
    assert [m["content"] for m in msgs] == ["first question", "Answer 1", "second question", "Answer 2"]
    assert len(client.get("/conversations", headers=headers(ALICE)).json()) == 1


def test_history_is_last_10_messages_in_order(client, pipeline):
    cid = send(client, ALICE, "q1").json()["conversation_id"]
    for i in range(2, 8):
        send(client, ALICE, f"q{i}", conversation_id=cid)
    send(client, ALICE, "q8", conversation_id=cid)

    history = pipeline.calls[-1]["history"]
    assert len(history) == 10
    assert history[0] == {"role": "user", "content": "q3"}
    assert history[-1] == {"role": "assistant", "content": "Answer 7"}
    assert [m["role"] for m in history] == ["user", "assistant"] * 5


def test_new_message_moves_conversation_to_top(client, pipeline):
    older = send(client, ALICE, "older chat").json()["conversation_id"]
    newer = send(client, ALICE, "newer chat").json()["conversation_id"]
    assert [c["id"] for c in client.get("/conversations", headers=headers(ALICE)).json()] == [newer, older]

    send(client, ALICE, "bump", conversation_id=older)
    assert [c["id"] for c in client.get("/conversations", headers=headers(ALICE)).json()] == [older, newer]


def test_other_users_conversation_is_404_and_not_answered(client, pipeline):
    cid = send(client, BOB, "bob's question").json()["conversation_id"]

    res = send(client, ALICE, "sneaky", conversation_id=cid)
    assert res.status_code == 404
    assert len(pipeline.calls) == 1  # only Bob's
    msgs = client.get(f"/conversations/{cid}", headers=headers(BOB)).json()["messages"]
    assert [m["content"] for m in msgs] == ["bob's question", "Answer 1"]


def test_unknown_conversation_is_404(client, pipeline):
    assert send(client, ALICE, "hi", conversation_id=str(uuid.uuid4())).status_code == 404
    assert pipeline.calls == []


def test_conversation_deleted_while_answering_is_404_and_saves_nothing(client, pipeline, monkeypatch):
    cid = send(client, ALICE, "first").json()["conversation_id"]

    real = pipeline.__call__

    def delete_mid_answer(db, user_id, message, history=None):
        result = real(db, user_id, message, history)
        assert client.delete(f"/conversations/{cid}", headers=headers(ALICE)).status_code == 204
        return result

    monkeypatch.setattr(chat_route, "handle_message", delete_mid_answer)
    assert send(client, ALICE, "second", conversation_id=cid).status_code == 404
    assert client.get("/conversations", headers=headers(ALICE)).json() == []


def test_pipeline_failure_saves_nothing(client, pipeline):
    pipeline.error = RuntimeError("LLM down")
    with pytest.raises(RuntimeError):
        send(client, ALICE, "hi")
    assert client.get("/conversations", headers=headers(ALICE)).json() == []
