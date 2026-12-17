"""LangGraph nodes that consult the semantic cache (see pipeline_graph.py)."""

import logging

from app.core.config import settings
from app.services.cache import semantic_cache
from app.services.cache.semantic_cache import CachedAnswer, CacheHit, normalize
from app.services.graph.state import ChatState

logger = logging.getLogger("app.services.cache.graph")


def _hit_update(hit: CacheHit) -> dict:
    """State for a cache hit: a complete answer, ready for END."""
    return {
        "answer": hit.answer,
        "answered_by": hit.answered_by,
        "sources": hit.sources,
        "followup_suggestions": hit.followups,
        "confidence": hit.confidence,
        "escalated": False,
        "escalation_reason": None,
        "cached": True,
        "cache_similarity": hit.similarity,
    }


_MISS = {"cached": False, "cache_similarity": None}


def cache_precheck(state: ChatState) -> dict:
    """Entry node. First message of a chat only: the raw message is already a
    standalone question, so a hit skips every LLM call. Later messages may
    lean on earlier ones ("and for women?"), so they wait for the refined
    query (cache_lookup)."""
    if not settings.semantic_cache_enabled or state.get("chat_history"):
        return _MISS
    hit = semantic_cache.lookup(state["raw_message"])
    return _hit_update(hit) if hit else _MISS


def cache_lookup(state: ChatState) -> dict:
    """After refine_and_classify, on the question path: look up the refined,
    standalone question."""
    if not settings.semantic_cache_enabled:
        return _MISS
    hit = semantic_cache.lookup(state.get("refined_query") or state["raw_message"])
    return _hit_update(hit) if hit else _MISS


def cache_router(state: ChatState) -> str:
    return "hit" if state.get("cached") else "miss"


_STORABLE_SOURCES = ("faq", "kb")


def cache_store(state: ChatState) -> dict:
    """After synthesize: remember a grounded answer for next time.

    Only FAQ/KB answers are stored. Chitchat, follow-up clarifications and
    escalations never reach this node, and the checks below hold the line
    if the graph changes. The answer is stored under the refined question,
    and also under the raw message on a chat's first turn, because that is
    what cache_precheck looks up before any LLM call."""
    if not settings.semantic_cache_enabled or state.get("cached"):
        return {}
    answer = (state.get("answer") or "").strip()
    answered_by = state.get("answered_by")
    if state.get("escalated") or answered_by not in _STORABLE_SOURCES or not answer:
        return {}

    entry = CachedAnswer(
        answer=answer,
        answered_by=answered_by,
        sources=list(state.get("sources") or []),
        followups=list(state.get("followup_suggestions") or []),
        confidence=state.get("confidence"),
    )
    raw = state["raw_message"]
    refined = state.get("refined_query") or raw
    semantic_cache.store(refined, entry)
    if not state.get("chat_history") and normalize(raw) != normalize(refined):
        semantic_cache.store(raw, entry)
    return {}
