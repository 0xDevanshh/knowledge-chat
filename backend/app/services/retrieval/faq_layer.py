import logging

from app.core.config import settings
from app.services.graph.state import ChatState
from app.services.retrieval.shared import search_with_retry
from app.services.cache.semantic_cache import normalize, same_question
from app.services.vectorstore.chroma_client import RetrievedChunk, faqs

logger = logging.getLogger("app.services.faq_layer")


def faq_search(state: ChatState) -> dict:
    attempt = state.get("faq_attempt", 0) + 1
    logger.info("FAQLayer: Attempt %d/%d", attempt, settings.max_layer_attempts)

    query, hits = search_with_retry(
        faqs,
        state,
        attempt,
        settings.faq_distance_threshold,
        settings.faq_top_k,
        settings.retry_loosen_factor,
    )

    update: dict = {"faq_attempt": attempt, "faq_query": query, "faq_hits": hits}
    if hits:
        logger.info("FAQLayer: %d hit(s) found on attempt %d", len(hits), attempt)
        update["retrieved_chunks"] = hits
        update["answered_by"] = "faq"
    else:
        logger.info("FAQLayer: No hits within threshold on attempt %d", attempt)
    return update


def direct_faq_match(state: ChatState) -> RetrievedChunk | None:
    """The closest FAQ hit if it is the user's question reworded: within
    faq_direct_answer_distance and passing the semantic cache's contrast-word
    guard (so "teenager" never gets the "adult" answer). None otherwise."""
    limit = settings.faq_direct_answer_distance
    hits = state.get("faq_hits") or []
    if limit <= 0 or not hits:
        return None
    best = min(hits, key=lambda h: h["distance"])
    faq_question = (best.get("metadata") or {}).get("question")
    query = state.get("refined_query") or state.get("raw_message") or ""
    if best["distance"] > limit or not faq_question:
        return None
    if not same_question(normalize(query), normalize(faq_question)):
        logger.info("FAQLayer: '%s' is close to FAQ '%s' but differs in meaning; not answering directly", query, faq_question)
        return None
    return best


def _faq_answer_text(document: str) -> str:
    """The answer part of a stored FAQ document ("Q: <question>", a newline,
    then "A: <answer>"; see scripts/ingest.py)."""
    _, sep, answer = document.partition("\nA:")
    return answer.strip() if sep else document.strip()


def faq_direct_answer(state: ChatState) -> dict:
    """Answer with the matching FAQ's own text: no LLM call."""
    hit = direct_faq_match(state)
    assert hit is not None  # only routed here when there is one
    logger.info(
        "FAQLayer: answering directly from FAQ '%s' (distance %.3f)",
        hit["metadata"].get("question"), hit["distance"],
    )
    source = hit["metadata"].get("source")
    return {
        "answer": _faq_answer_text(hit["document"]),
        "answered_by": "faq",
        "retrieved_chunks": [hit],
        "sources": [source] if source else [],
        "escalated": False,
        "faq_relevant": True,
    }


def faq_router(state: ChatState) -> str:
    if state.get("faq_hits"):
        return "direct" if direct_faq_match(state) else "found"
    if state.get("faq_attempt", 0) < settings.max_layer_attempts:
        return "retry"
    return "give_up"
