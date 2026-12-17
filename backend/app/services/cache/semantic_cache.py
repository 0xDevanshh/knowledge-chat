"""Semantic answer cache: reuse a recent answer for the same question asked
again in different words, skipping retrieval and the LLM.

Entries live in their own Chroma collection (cosine distance, the same local
embedding model as FAQ/KB). The document is the normalized question; the
answer and its metadata ride along in the entry's metadata.

Why distance alone isn't enough
-------------------------------
Measured with the local model (all-MiniLM-L6-v2), questions that differ only in
a qualifier embed almost identically, often closer than genuine re-wordings:

    "...eat 30 minutes before a long morning run..." / "...after..."   0.013
    "should I stretch before lifting..." / "should I not stretch..."   0.012
    "is it safe to do intense strength training..." / "...unsafe..."   0.015
    "is running good for your knees" / "...bad..."                     0.064
    "how many hours of sleep do adults need" / "...an adult need..."   0.094 (same question)

No threshold separates these, so a hit must also pass a contrast guard: the
two questions must agree on negation, on any numbers, and on the value of each
contrast group (timing, sex, age, polarity, ...). Swapped nouns (vitamin C vs
D, squats vs lunges) are far apart in embedding space already (>= 0.25), so
the guard only needs to cover these small "function" words.

Every public function catches its own errors: a cache failure is logged and
behaves as a miss, never breaking a chat.
"""

import json
import logging
import re
import threading
import time
import uuid
from dataclasses import dataclass, field

from app.core import timing
from app.core.config import settings
from app.services.vectorstore.chroma_client import semantic_cache as _collection

logger = logging.getLogger("app.services.cache")

# Candidates fetched per lookup; the closest passing all checks wins.
_CANDIDATES = 5

# ---------------------------------------------------------------- normalizing

_PUNCT = re.compile(r"[^\w\s']")


def normalize(query: str) -> str:
    """Lowercase, drop punctuation, collapse whitespace."""
    return " ".join(_PUNCT.sub(" ", query.lower()).split())


# ------------------------------------------------------------- contrast guard

_NEGATIONS = {
    "not", "no", "never", "without", "avoid", "dont", "don't", "doesnt", "doesn't",
    "cant", "can't", "cannot", "isnt", "isn't", "shouldnt", "shouldn't", "wont", "won't",
}

# word -> (group, value). Two questions match only if, for every group, they
# mention the same values (or neither mentions the group).
_CONTRAST: dict[str, tuple[str, str]] = {}


def _group(name: str, **values: str) -> None:
    for value, words in values.items():
        for w in words.split():
            _CONTRAST[w] = (name, value)


_group("timing", before="before pre", during="during", after="after post")
_group("sex", male="man men male males boy boys", female="woman women female females girl girls")
_group(
    "age",
    child="child children kid kids baby babies infant infants toddler toddlers",
    teen="teen teens teenager teenagers adolescent adolescents",
    adult="adult adults",
    senior="senior seniors elderly older",
)
_group("polarity", good="good benefit benefits pros healthy", bad="bad risk risks cons unhealthy harmful")
_group("safety", safe="safe", unsafe="unsafe dangerous")
_group(
    "direction",
    up="gain gaining increase increasing raise raising more higher bulk bulking",
    down="loss lose losing decrease decreasing reduce reducing lower less fewer cut cutting",
)
_group("degree", min="minimum least", max="maximum most")
_group("pregnancy", yes="pregnant pregnancy")


def _signature(text: str) -> tuple[bool, frozenset[str], frozenset[tuple[str, str]]]:
    tokens = text.split()
    negated = sum(t in _NEGATIONS for t in tokens) % 2 == 1
    numbers = frozenset(t for t in tokens if any(c.isdigit() for c in t))
    contrasts = frozenset(_CONTRAST[t] for t in tokens if t in _CONTRAST)
    return negated, numbers, contrasts


def same_question(a: str, b: str) -> bool:
    """False if normalized questions a and b differ in negation, numbers or a
    contrast word (before/after, men/women, good/bad, ...)."""
    return _signature(a) == _signature(b)


# --------------------------------------------------------------------- public


@dataclass
class CachedAnswer:
    """What gets stored for a question."""

    answer: str
    answered_by: str | None
    sources: list[str] = field(default_factory=list)
    followups: list[str] = field(default_factory=list)
    confidence: float | None = None


@dataclass
class CacheHit:
    answer: str
    answered_by: str | None
    sources: list[str]
    followups: list[str]
    confidence: float | None
    similarity: float
    cached_query: str


_lock = threading.Lock()
_hits = 0
_misses = 0


def _count(hit: bool) -> None:
    global _hits, _misses
    with _lock:
        if hit:
            _hits += 1
        else:
            _misses += 1


def _expired(meta: dict, now: float) -> bool:
    return now - float(meta.get("created_at", 0)) > settings.cache_ttl_seconds


def _candidates(text: str) -> list[tuple[str, str, dict, float]]:
    """(id, document, metadata, distance), closest first."""
    count = _collection.count()
    if count == 0:
        return []
    res = _collection.query(
        query_texts=[text],
        n_results=min(_CANDIDATES, count),
        include=["documents", "metadatas", "distances"],
    )
    return list(zip(res["ids"][0], res["documents"][0], res["metadatas"][0], res["distances"][0]))


def _purge_expired(now: float) -> None:
    _collection.delete(where={"created_at": {"$lt": now - settings.cache_ttl_seconds}})


def lookup(query: str) -> CacheHit | None:
    """A fresh cached answer to the same question, or None (a miss)."""
    with timing.timed("cache_lookup"):
        return _lookup(query)


def _lookup(query: str) -> CacheHit | None:
    if not settings.semantic_cache_enabled:
        return None
    try:
        text = normalize(query)
        if not text:
            _count(False)
            return None
        now = time.time()
        expired: list[str] = []
        hit: CacheHit | None = None
        for entry_id, doc, meta, distance in _candidates(text):
            meta = meta or {}
            if _expired(meta, now):
                expired.append(entry_id)
                continue
            if distance > settings.cache_distance_threshold:
                break  # sorted: nothing closer follows
            if not same_question(text, doc):
                logger.info("Cache: near match rejected by contrast guard (%.3f): %r vs %r", distance, text, doc)
                continue
            confidence = meta.get("confidence")
            hit = CacheHit(
                answer=str(meta.get("answer", "")),
                answered_by=meta.get("answered_by") or None,
                sources=json.loads(meta.get("sources", "[]")),
                followups=json.loads(meta.get("followups", "[]")),
                confidence=float(confidence) if confidence is not None and confidence >= 0 else None,
                similarity=round(1 - distance, 4),
                cached_query=doc,
            )
            break
        if expired:
            _collection.delete(ids=expired)
        if hit and not hit.answer:
            hit = None
        _count(hit is not None)
        if hit:
            logger.info("Cache: hit (similarity %.3f) for %r -> %r", hit.similarity, text, hit.cached_query)
        return hit
    except Exception:
        logger.exception("Cache: lookup failed; treating as a miss")
        _count(False)
        return None


def store(query: str, result: CachedAnswer) -> bool:
    """Cache `result` as the answer to `query`, replacing an entry for the same
    question if there is one. Returns whether anything was stored."""
    if not settings.semantic_cache_enabled:
        return False
    try:
        text = normalize(query)
        if not text or not result.answer.strip():
            return False
        now = time.time()
        _purge_expired(now)
        same = [
            entry_id
            for entry_id, doc, _meta, distance in _candidates(text)
            if distance <= settings.cache_distance_threshold and same_question(text, doc)
        ]
        if same:
            _collection.delete(ids=same)
        metadata: dict = {
            "answer": result.answer,
            "answered_by": result.answered_by or "",
            "sources": json.dumps(result.sources),
            "followups": json.dumps(result.followups),
            # Chroma metadata can't hold None: -1 means "no confidence".
            "confidence": float(result.confidence) if result.confidence is not None else -1.0,
            "created_at": now,
        }
        _collection.add(ids=[uuid.uuid4().hex], documents=[text], metadatas=[metadata])
        logger.info("Cache: stored %r (replaced %d)", text, len(same))
        return True
    except Exception:
        logger.exception("Cache: store failed")
        return False


def clear() -> int:
    """Delete every entry. Returns how many were removed (0 on failure)."""
    try:
        ids = _collection.get(include=[])["ids"]
        if ids:
            _collection.delete(ids=ids)
        logger.info("Cache: cleared %d entr%s", len(ids), "y" if len(ids) == 1 else "ies")
        return len(ids)
    except Exception:
        logger.exception("Cache: clear failed")
        return 0


def stats() -> dict:
    """Entry count, plus hits and misses since startup."""
    with _lock:
        hits, misses = _hits, _misses
    try:
        entries: int | None = _collection.count()
    except Exception:
        logger.exception("Cache: count failed")
        entries = None
    total = hits + misses
    return {
        "enabled": settings.semantic_cache_enabled,
        "entries": entries,
        "hits": hits,
        "misses": misses,
        "hit_rate": round(hits / total, 4) if total else None,
        "distance_threshold": settings.cache_distance_threshold,
        "ttl_seconds": settings.cache_ttl_seconds,
    }


def reset_stats() -> None:
    """Zero the hit/miss counters (tests)."""
    global _hits, _misses
    with _lock:
        _hits = 0
        _misses = 0
