"""Semantic cache admin API: hit/miss stats and a manual clear.

Only registered when `settings.enable_kb_manager` is true (see `app/main.py`),
alongside the knowledge-base manager it belongs with.
"""

from fastapi import APIRouter

from app.services.cache import semantic_cache

router = APIRouter(prefix="/cache", tags=["cache"])


@router.get("/stats")
def get_cache_stats() -> dict:
    return semantic_cache.stats()


@router.delete("")
def clear_cache() -> dict:
    return {"cleared": semantic_cache.clear()}
