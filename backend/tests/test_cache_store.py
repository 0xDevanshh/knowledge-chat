"""What the pipeline writes to the semantic cache, and when the cache is
invalidated. Every LLM-backed node is a recording fake (see
test_pipeline_cache.py), so no test reaches Groq."""

import io

import pytest

from app.core.config import settings
from app.services.cache import semantic_cache as cache
from app.services.cache.graph_nodes import cache_store
from app.services.cache.semantic_cache import CachedAnswer
from app.services.followup import _FOLLOWUP_PREFIX
from app.services.graph import pipeline_graph
from tests.test_pipeline_cache import CHUNK, HISTORY, run

KB_CHUNK = {"document": "Strength training builds muscle.", "metadata": {"source": "fitness.md"}, "distance": 0.2}


class Fakes:
    def __init__(self):
        self.calls: list[str] = []
        self.refined = "how much water should i drink per day"
        self.chitchat = False
        self.faq_hit = True
        self.kb_confidence = 0.9
        self.answer = "Fresh: about 2 litres a day."

    def refine(self, raw, history):
        self.calls.append("refine")
        return self.refined, "nutrition", {}, self.chitchat

    def faq_search(self, state):
        self.calls.append("faq_search")
        if not self.faq_hit:
            return {"faq_attempt": settings.max_layer_attempts, "faq_hits": []}
        return {"faq_attempt": 1, "faq_query": state["refined_query"], "faq_hits": [CHUNK],
                "retrieved_chunks": [CHUNK], "answered_by": "faq", "confidence": None}

    def relevance(self, state):
        self.calls.append("faq_relevance")
        return {"faq_relevant": True}

    def kb_search(self, state):
        self.calls.append("kb_search")
        return {"kb_attempt": 1, "kb_hits": [KB_CHUNK], "retrieved_chunks": [KB_CHUNK], "answered_by": "kb"}

    def score(self, state):
        self.calls.append("score_confidence")
        return {"confidence": self.kb_confidence}

    def synthesize(self, state):
        self.calls.append("synthesize")
        return {"answer": self.answer, "escalated": False, "sources": ["nutrition.json"]}

    def chitchat_reply(self, state):
        self.calls.append("chitchat")
        return {"answer": "Hi there!", "escalated": False, "sources": []}

    def followups(self, state):
        self.calls.append("suggest_followups")
        return {"answer": _FOLLOWUP_PREFIX + "\n- How much protein?", "followup_suggestions": ["How much protein?"]}

    def make_escalate(self, db):
        def escalate(state):
            self.calls.append("escalate")
            return {"answer": "Let me connect you with support.", "escalated": True, "escalation_reason": "low_confidence"}
        return escalate


@pytest.fixture()
def fakes(monkeypatch):
    f = Fakes()
    for name, fn in [
        ("refine_and_classify", f.refine),
        ("faq_search", f.faq_search),
        ("check_faq_relevance", f.relevance),
        ("kb_search", f.kb_search),
        ("score_confidence", f.score),
        ("synthesize", f.synthesize),
        ("chitchat_reply", f.chitchat_reply),
        ("suggest_followups", f.followups),
        ("make_escalate_node", f.make_escalate),
    ]:
        monkeypatch.setattr(pipeline_graph, name, fn)
    return f


@pytest.fixture()
def stored(monkeypatch):
    """Records every (query, answer) the pipeline stores."""
    seen: list[tuple[str, CachedAnswer]] = []
    real = cache.store

    def spy(query, result):
        seen.append((query, result))
        return real(query, result)

    monkeypatch.setattr(cache, "store", spy)
    return seen


# --- what gets stored --------------------------------------------------------


def test_faq_answer_stored_under_refined_and_raw_first_message(fakes, stored):
    result = run("How much water do I need??")
    assert result.answered_by == "faq" and not result.cached
    assert [q for q, _ in stored] == ["how much water should i drink per day", "How much water do I need??"]
    entry = stored[0][1]
    assert entry.answer == "Fresh: about 2 litres a day."
    assert entry.answered_by == "faq"
    assert entry.sources == ["nutrition.json"]
    assert cache.stats()["entries"] == 2


def test_raw_not_stored_twice_when_it_normalizes_to_refined(fakes, stored):
    run("How much water should I drink per day?")
    assert [q for q, _ in stored] == ["how much water should i drink per day"]


def test_later_turn_stored_only_under_refined_query(fakes, stored):
    run("and for athletes?", HISTORY)
    assert [q for q, _ in stored] == ["how much water should i drink per day"]


def test_kb_answer_stored_with_confidence(fakes, stored):
    fakes.faq_hit = False
    fakes.refined = "what are the benefits of strength training"
    result = run("why lift weights")
    assert result.answered_by == "kb"
    assert "kb_search" in fakes.calls and "synthesize" in fakes.calls
    assert stored and stored[0][1].answered_by == "kb"
    assert stored[0][1].confidence == 0.9


def test_stored_answer_is_served_next_time_without_llm(fakes):
    run("How much water do I need??")
    fakes.calls.clear()
    again = run("how much water do i need")
    assert again.cached
    assert again.answer == "Fresh: about 2 litres a day."
    assert fakes.calls == []


def test_cache_hit_is_not_stored_again(fakes, stored):
    run("How much water do I need??")
    stored.clear()
    assert run("How much water do I need??").cached
    assert stored == []


def test_chitchat_not_stored(fakes, stored):
    fakes.chitchat = True
    result = run("hello!")
    assert fakes.calls == ["refine", "chitchat"]
    assert result.answer == "Hi there!"
    assert stored == []
    assert cache.stats()["entries"] == 0


def test_followup_clarification_not_stored(fakes, stored):
    fakes.faq_hit = False
    fakes.kb_confidence = 0.0
    result = run("tell me about something obscure")
    assert "suggest_followups" in fakes.calls
    assert result.answer.startswith(_FOLLOWUP_PREFIX)
    assert stored == []


def test_escalation_not_stored(fakes, stored):
    fakes.faq_hit = False
    fakes.kb_confidence = 0.0
    history = [{"role": "assistant", "content": _FOLLOWUP_PREFIX}] * settings.max_followup_attempts
    result = run("still nothing?", history)
    assert "escalate" in fakes.calls
    assert result.escalated
    assert stored == []


def test_empty_answer_not_stored(fakes, stored):
    fakes.answer = "   "
    run("How much water do I need??")
    assert stored == []


def test_nothing_stored_when_cache_disabled(fakes, stored, monkeypatch):
    monkeypatch.setattr(settings, "semantic_cache_enabled", False)
    run("How much water do I need??")
    assert stored == []


# --- the node's own guards (in case the graph is rewired) --------------------

BASE_STATE = {
    "raw_message": "how much water",
    "refined_query": "how much water should i drink per day",
    "chat_history": [],
    "answer": "About 2 litres.",
    "answered_by": "faq",
    "escalated": False,
    "sources": [],
    "followup_suggestions": [],
    "confidence": None,
    "cached": False,
}


@pytest.mark.parametrize(
    "override",
    [
        {"escalated": True},
        {"answered_by": None},  # chitchat / no retrieval source
        {"answered_by": "support"},
        {"answer": ""},
        {"answer": None},
        {"cached": True},
    ],
    ids=["escalated", "no-source", "other-source", "empty", "none", "already-cached"],
)
def test_cache_store_node_skips(override, stored):
    assert cache_store({**BASE_STATE, **override}) == {}
    assert stored == []


def test_cache_store_node_stores_valid_answer(stored):
    cache_store(BASE_STATE)
    assert [q for q, _ in stored] == ["how much water should i drink per day", "how much water"]


# --- expiry ------------------------------------------------------------------


def test_expired_pipeline_entry_misses_and_reruns(fakes, monkeypatch):
    run("How much water do I need??")
    real_time = cache.time.time
    monkeypatch.setattr(cache.time, "time", lambda: real_time() + settings.cache_ttl_seconds + 60)
    fakes.calls.clear()
    result = run("How much water do I need??")
    assert not result.cached
    assert "synthesize" in fakes.calls


# --- invalidation on knowledge-base changes ----------------------------------

KB = "/api/knowledge-base"


def _seed_cache():
    cache.store("how much water should i drink per day", CachedAnswer(answer="2 litres", answered_by="faq"))
    assert cache.stats()["entries"] == 1


def _upload(client, name="guide.txt"):
    return client.post(
        f"{KB}/documents",
        files={"file": (name, io.BytesIO(b"Hydration matters. " * 40), "text/plain")},
        data={"category": "nutrition"},
    )


def test_upload_clears_cache(client):
    _seed_cache()
    assert _upload(client).status_code == 201
    assert cache.stats()["entries"] == 0
    assert cache.lookup("how much water should i drink per day") is None


def test_failed_upload_indexing_still_clears_cache(client):
    _seed_cache()
    resp = client.post(
        f"{KB}/documents",
        files={"file": ("blank.txt", io.BytesIO(b"   \n  "), "text/plain")},
        data={"category": "nutrition"},
    )
    assert resp.status_code == 422
    assert cache.stats()["entries"] == 0


def test_reindex_clears_cache(client):
    doc_id = _upload(client).json()["document"]["id"]
    _seed_cache()
    assert client.post(f"{KB}/documents/{doc_id}/reindex").status_code == 200
    assert cache.stats()["entries"] == 0


def test_delete_clears_cache(client):
    doc_id = _upload(client).json()["document"]["id"]
    _seed_cache()
    assert client.delete(f"{KB}/documents/{doc_id}").status_code == 200
    assert cache.stats()["entries"] == 0


def test_listing_does_not_clear_cache(client):
    _seed_cache()
    assert client.get(f"{KB}/documents").status_code == 200
    assert client.get(f"{KB}/stats").status_code == 200
    assert cache.stats()["entries"] == 1


def test_ingest_script_clears_cache(tmp_path, monkeypatch, capsys):
    from scripts import ingest

    (tmp_path / "fitness").mkdir()
    (tmp_path / "fitness" / "notes.txt").write_text("Stretch after workouts. " * 30)
    _seed_cache()
    monkeypatch.setattr("sys.argv", ["ingest", "--collection", "knowledge_base", "--path", str(tmp_path)])
    ingest.main()
    assert cache.stats()["entries"] == 0
    assert "cleared 1 semantic cache entr(ies)" in capsys.readouterr().out
