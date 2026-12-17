"""The semantic cache inside the LangGraph pipeline. Every LLM-backed node and
retrieval is replaced with a recording fake, so each test can assert exactly
which steps ran (and that a hit makes no LLM calls)."""

import pytest

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.cache import semantic_cache as cache
from app.services.cache.semantic_cache import CachedAnswer
from app.services.graph import pipeline_graph
from app.services.pipeline import handle_message

CHUNK = {"document": "Q: How much water?\nA: About 2 litres a day.", "metadata": {"source": "nutrition.json"}, "distance": 0.1}
CACHED = CachedAnswer(answer="Cached: about 2 litres.", answered_by="faq", sources=["nutrition.json"], followups=[], confidence=None)


class Fakes:
    def __init__(self):
        self.calls: list[str] = []
        self.refined = "how much water should i drink per day"
        self.chitchat = False

    def refine(self, raw, history):
        self.calls.append("refine")  # LLM
        return self.refined, "nutrition", {}, self.chitchat

    def faq_search(self, state):
        self.calls.append("faq_search")
        return {"faq_attempt": 1, "faq_query": state["refined_query"], "faq_hits": [CHUNK],
                "retrieved_chunks": [CHUNK], "answered_by": "faq", "confidence": None}

    def relevance(self, state):
        self.calls.append("faq_relevance")  # LLM
        return {"faq_relevant": True}

    def synthesize(self, state):
        self.calls.append("synthesize")  # LLM
        return {"answer": "Fresh: about 2 litres a day.", "escalated": False, "sources": ["nutrition.json"]}

    def chitchat_reply(self, state):
        self.calls.append("chitchat")  # LLM
        return {"answer": "Hi there!", "escalated": False, "sources": []}


@pytest.fixture()
def fakes(monkeypatch):
    f = Fakes()
    monkeypatch.setattr(pipeline_graph, "refine_and_classify", f.refine)
    monkeypatch.setattr(pipeline_graph, "faq_search", f.faq_search)
    monkeypatch.setattr(pipeline_graph, "check_faq_relevance", f.relevance)
    monkeypatch.setattr(pipeline_graph, "synthesize", f.synthesize)
    monkeypatch.setattr(pipeline_graph, "chitchat_reply", f.chitchat_reply)
    return f


@pytest.fixture()
def lookups(monkeypatch):
    """Records every query sent to the cache."""
    seen: list[str] = []
    real = cache.lookup

    def spy(query):
        seen.append(query)
        return real(query)

    monkeypatch.setattr(cache, "lookup", spy)
    return seen


def run(message, history=None):
    db = SessionLocal()
    try:
        return handle_message(db, "user-1", message, history or [])
    finally:
        db.close()


HISTORY = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "Hello!"}]


def test_first_message_hit_makes_no_llm_calls(fakes, lookups):
    cache.store("How much water should I drink daily?", CACHED)
    result = run("how much water should i drink daily")
    assert fakes.calls == []
    assert lookups == ["how much water should i drink daily"]
    assert result.cached is True
    assert result.cache_similarity == pytest.approx(1.0, abs=1e-3)
    assert result.answer == CACHED.answer
    assert result.answered_by == "faq"
    assert result.sources == ["nutrition.json"]
    assert result.escalated is False


def test_follow_up_hit_only_calls_refine(fakes, lookups):
    cache.store("how much water should I drink per day", CACHED)
    result = run("and per day?", HISTORY)
    assert fakes.calls == ["refine"]
    # No precheck with history: only the refined query is looked up.
    assert lookups == [fakes.refined]
    assert result.cached is True
    assert result.answer == CACHED.answer


def test_follow_up_skips_precheck_even_for_a_cached_raw_message(fakes, lookups):
    cache.store("and for women?", CachedAnswer("wrong context", "faq"))
    fakes.refined = "how much protein do women need"
    result = run("and for women?", HISTORY)
    assert lookups == ["how much protein do women need"]
    assert result.cached is False
    assert fakes.calls == ["refine", "faq_search", "faq_relevance", "synthesize"]


def test_miss_runs_the_normal_path(fakes, lookups):
    cache.store("how much sleep do adults need", CACHED)
    result = run("How much water should I drink daily?")
    assert fakes.calls == ["refine", "faq_search", "faq_relevance", "synthesize"]
    assert lookups == ["How much water should I drink daily?", fakes.refined]
    assert result.cached is False
    assert result.cache_similarity is None
    assert result.answer == "Fresh: about 2 litres a day."


def test_refined_query_hit_after_raw_miss(fakes, lookups):
    # Raw wording too different to match, but refine normalizes it.
    cache.store("how much water should i drink per day", CACHED)
    result = run("hydration?? like how many litres")
    assert fakes.calls == ["refine"]
    assert result.cached is True


def test_chitchat_never_consults_the_refined_lookup(fakes, lookups):
    fakes.chitchat = True
    fakes.refined = "hello"
    cache.store("hello", CachedAnswer("cached hello", "faq"))
    result = run("hey there", HISTORY)
    assert fakes.calls == ["refine", "chitchat"]
    assert lookups == []
    assert result.answer == "Hi there!"
    assert result.cached is False


def test_disabled_cache_passes_straight_through(fakes, lookups, monkeypatch):
    cache.store("How much water should I drink daily?", CACHED)
    monkeypatch.setattr(settings, "semantic_cache_enabled", False)
    result = run("How much water should I drink daily?")
    assert lookups == []
    assert fakes.calls == ["refine", "faq_search", "faq_relevance", "synthesize"]
    assert result.cached is False
    assert result.answer == "Fresh: about 2 litres a day."


def test_broken_cache_falls_back_to_the_normal_path(fakes, monkeypatch):
    class Broken:
        def __getattr__(self, name):
            raise RuntimeError("chroma down")

    monkeypatch.setattr(cache, "_collection", Broken())
    result = run("How much water should I drink daily?")
    assert fakes.calls == ["refine", "faq_search", "faq_relevance", "synthesize"]
    assert result.cached is False
    assert result.answer == "Fresh: about 2 litres a day."
