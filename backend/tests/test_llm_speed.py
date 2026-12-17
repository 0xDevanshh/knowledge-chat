"""Faster cache misses: LLM request options (fast model, low reasoning effort,
token cap, few retries) and answering near-exact FAQ questions directly.
The Groq client is always a fake; no test reaches the real service."""

import pytest

from app.core.config import settings
from app.services import chitchat, followup, llm, query_understanding, synthesis
from app.services.cache import semantic_cache as cache
from app.services.retrieval import confidence, faq_layer, faq_relevance
from app.services.retrieval.faq_layer import _faq_answer_text, direct_faq_match
from tests.test_cache_store import Fakes as StoreFakes
from tests.test_cache_store import fakes, stored  # noqa: F401 (fixtures)
from tests.test_pipeline_cache import run

# --- request options ------------------------------------------------------------


class RecordingClient:
    def __init__(self):
        self.requests: list[dict] = []
        self.chat = self
        self.completions = self

    def create(self, **kwargs):
        self.requests.append(kwargs)

        class Msg:
            content = "ok"

        class Choice:
            message = Msg()

        class Resp:
            choices = [Choice()]

        return Resp()


@pytest.fixture()
def groq(monkeypatch):
    client = RecordingClient()
    monkeypatch.setattr(llm, "_client", client)
    return client


def test_default_call_uses_main_model_with_low_effort_and_cap(groq):
    assert llm.chat_completion("system", "user") == "ok"
    req = groq.requests[0]
    assert req["model"] == settings.groq_model
    assert req["reasoning_effort"] == "low"
    assert req["max_completion_tokens"] == settings.llm_max_tokens
    assert "temperature" not in req


def test_fast_call_uses_fast_model(groq):
    llm.chat_completion("system", "user", temperature=0, fast=True)
    req = groq.requests[0]
    assert req["model"] == settings.groq_fast_model == "openai/gpt-oss-20b"
    assert req["temperature"] == 0
    assert req["reasoning_effort"] == "low"


def test_reasoning_effort_only_sent_to_gpt_oss(groq, monkeypatch):
    monkeypatch.setattr(settings, "groq_fast_model", "qwen/qwen3.8-27b")
    llm.chat_completion("system", "user", fast=True)
    assert "reasoning_effort" not in groq.requests[0]


def test_reasoning_effort_can_be_turned_off(groq, monkeypatch):
    monkeypatch.setattr(settings, "llm_reasoning_effort", "")
    llm.chat_completion("system", "user")
    assert "reasoning_effort" not in groq.requests[0]


def test_client_retries_are_limited():
    assert llm._client.max_retries == settings.llm_max_retries == 1


# --- which calls use the fast model -------------------------------------------------


@pytest.fixture()
def calls(monkeypatch):
    """Records (module, fast) for every chat_completion call."""
    seen: list[tuple[str, bool]] = []

    def recorder(name, reply):
        def fake(system, user, temperature=None, *, fast=False):
            seen.append((name, fast))
            return reply
        return fake

    monkeypatch.setattr(query_understanding, "chat_completion", recorder("refine", '{"refined_query": "q", "intent": "general", "entities": {}, "is_chitchat": false}'))
    monkeypatch.setattr(faq_relevance, "chat_completion", recorder("faq_relevance", "1"))
    monkeypatch.setattr(confidence, "chat_completion", recorder("confidence", "0.9"))
    monkeypatch.setattr(synthesis, "chat_completion", recorder("synthesis", "Answer"))
    monkeypatch.setattr(chitchat, "chat_completion", recorder("chitchat", "Hi"))
    monkeypatch.setattr(followup, "chat_completion", recorder("followup", '["Q?"]'))
    return seen


HIT = {"document": "Q: How much water?\nA: About 2 litres.", "metadata": {"source": "n.json"}, "distance": 0.2}


def test_classification_calls_are_fast_and_answers_are_not(calls):
    query_understanding.refine_and_classify("how much water")
    faq_relevance.check_faq_relevance({"faq_hits": [HIT], "refined_query": "q"})
    confidence.score_confidence({"refined_query": "q", "kb_hits": [HIT], "retrieved_chunks": [HIT]})
    synthesis.synthesize({"retrieved_chunks": [HIT], "refined_query": "q"})
    chitchat.chitchat_reply({"raw_message": "hi", "chat_history": []})
    followup.suggest_followups({"refined_query": "q", "raw_message": "q", "chat_history": [], "retrieved_chunks": [HIT], "kb_hits": [HIT]})
    assert dict(calls) == {
        "refine": True, "faq_relevance": True, "confidence": True,
        "synthesis": False, "chitchat": False, "followup": False,
    }


# --- direct FAQ answers ----------------------------------------------------------------


def faq_hit(question, distance, answer="Adults need 7 or more hours.", source="healthy_lifestyle.json"):
    return {
        "document": f"Q: {question}\nA: {answer}",
        "metadata": {"question": question, "source": source},
        "distance": distance,
    }


ADULT = "How much sleep should an adult get?"


@pytest.mark.parametrize(
    ("query", "hits", "expected"),
    [
        ("how much sleep should an adult get", [faq_hit(ADULT, 0.03)], ADULT),
        ("how many hours of sleep does an adult need", [faq_hit(ADULT, 0.137)], ADULT),
        ("how much sleep should a teenager get", [faq_hit(ADULT, 0.10)], None),  # guard
        ("is sitting for long periods healthy", [faq_hit("Is sitting for long periods unhealthy?", 0.071)], None),
        ("how can i sleep better", [faq_hit("How can I improve my sleep habits?", 0.181)], None),  # too far
        ("anything", [], None),
    ],
    ids=["near-exact", "reworded", "age-differs", "negation", "too-far", "no-hits"],
)
def test_direct_faq_match(query, hits, expected):
    match = direct_faq_match({"refined_query": query, "faq_hits": hits})
    assert (match["metadata"]["question"] if match else None) == expected


def test_direct_match_picks_closest_hit():
    hits = [faq_hit("What are healthy fats?", 0.12), faq_hit("What are healthy fats?", 0.05, answer="Closest")]
    assert direct_faq_match({"refined_query": "what are healthy fats", "faq_hits": hits})["distance"] == 0.05


def test_direct_match_needs_stored_question():
    hit = {"document": "Q: x\nA: y", "metadata": {"source": "a.json"}, "distance": 0.01}
    assert direct_faq_match({"refined_query": "x", "faq_hits": [hit]}) is None


def test_direct_match_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "faq_direct_answer_distance", 0)
    assert direct_faq_match({"refined_query": "how much sleep should an adult get", "faq_hits": [faq_hit(ADULT, 0.01)]}) is None


def test_faq_answer_text():
    assert _faq_answer_text("Q: Why?\nA: Because it helps.\nMore detail.") == "Because it helps.\nMore detail."
    assert _faq_answer_text("no prefix at all") == "no prefix at all"


# --- through the graph ---------------------------------------------------------------------


@pytest.fixture()
def faq_fakes(fakes, monkeypatch):
    """test_cache_store's fakes, with faq_search returning a real-looking FAQ hit."""
    fakes.hit = faq_hit(ADULT, 0.03)

    def faq_search(state):
        fakes.calls.append("faq_search")
        return {"faq_attempt": 1, "faq_query": state["refined_query"], "faq_hits": [fakes.hit],
                "retrieved_chunks": [fakes.hit], "answered_by": "faq", "confidence": None}

    from app.services.graph import pipeline_graph
    monkeypatch.setattr(pipeline_graph, "faq_search", faq_search)
    return fakes


def test_near_exact_faq_question_skips_relevance_and_synthesis(faq_fakes, stored):
    faq_fakes.refined = "how much sleep should an adult get"
    result = run("How much sleep should an adult get?")
    assert faq_fakes.calls == ["refine", "faq_search"]  # one LLM call (refine) instead of three
    assert result.answer == "Adults need 7 or more hours."
    assert result.answered_by == "faq"
    assert result.sources == ["healthy_lifestyle.json"]
    assert not result.escalated and not result.cached
    assert stored and stored[0][1].answer == "Adults need 7 or more hours."


def test_look_alike_question_still_goes_through_the_llm(faq_fakes):
    faq_fakes.refined = "how much sleep should a teenager get"
    faq_fakes.hit = faq_hit(ADULT, 0.10)
    result = run("How much sleep should a teenager get?")
    assert faq_fakes.calls == ["refine", "faq_search", "faq_relevance", "synthesize"]
    assert result.answer == StoreFakes().answer


def test_direct_answers_disabled_uses_full_path(faq_fakes, monkeypatch):
    monkeypatch.setattr(settings, "faq_direct_answer_distance", 0)
    faq_fakes.refined = "how much sleep should an adult get"
    run("How much sleep should an adult get?")
    assert faq_fakes.calls == ["refine", "faq_search", "faq_relevance", "synthesize"]


def test_direct_answer_is_served_from_cache_next_time(faq_fakes):
    faq_fakes.refined = "how much sleep should an adult get"
    run("How much sleep should an adult get?")
    faq_fakes.calls.clear()
    again = run("how much sleep should an adult get")
    assert again.cached and faq_fakes.calls == []
    assert cache.stats()["hits"] >= 1
