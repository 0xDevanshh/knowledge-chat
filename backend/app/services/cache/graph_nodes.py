"""LangGraph nodes that consult the semantic cache (see pipeline_graph.py)."""

import logging

from app.core.config import settings
from app.services.cache import semantic_cache
from app.services.cache.semantic_cache import CacheHit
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
