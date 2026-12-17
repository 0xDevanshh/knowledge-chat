"""Semantic cache: threshold behaviour with the real local embedding model
(no LLM), plus expiry, replacement, stats and failure handling."""

import pytest

from app.core.config import settings
from app.services.cache import semantic_cache as cache
from app.services.cache.semantic_cache import CachedAnswer

ANSWER = CachedAnswer(
    answer="Drink about 2 litres.",
    answered_by="faq",
    sources=["nutrition.json"],
    followups=["What about during exercise?"],
    confidence=None,
)

# Re-wordings of the same question: must hit.
SAME = [
    ("How much water should I drink daily?", "how much water should i drink every day"),
    ("how many hours of sleep do adults need", "how much sleep does an adult need each night"),
    ("what are the stages of sleep", "What are the different sleep stages??"),
    ("how often should I do cardio", "how many times a week should i do cardio"),
    ("what should I eat before a workout", "what should i eat before my workout"),
    ("benefits of strength training", "What are the benefits of strength training?"),
    ("tips for better sleep", "tips for getting better sleep"),
    ("how much protein do I need per day", "How much protein do I need each day?"),
    ("is it ok to exercise every day", "is it okay to exercise every day"),
    ("How much water should I drink a day?", "how much water should I drink in a day"),
]

# Look-alikes asking something different: must miss. Several embed closer
# than the pairs above; the contrast guard catches those.
DIFFERENT = [
    ("protein needs for men", "protein needs for women"),
    ("best exercise for weight loss", "best exercise for weight gain"),
    ("how much water should I drink a day", "how much coffee should I drink a day"),
    ("what to eat before a workout", "what to eat after a workout"),
    ("how much sleep do adults need", "how much sleep do children need"),
    ("benefits of cardio", "risks of cardio"),
    ("is running good for your knees", "is running bad for your knees"),
    ("how many calories to lose weight", "how many calories to gain weight"),
    ("stretching before exercise", "stretching after exercise"),
    ("what should I eat about 30 minutes before a long morning run to keep my energy up",
     "what should I eat about 30 minutes after a long morning run to keep my energy up"),
    ("should I stretch before lifting heavy weights at the gym",
     "should I not stretch before lifting heavy weights at the gym"),
    ("is it safe to do intense strength training every single day of the week",
     "is it unsafe to do intense strength training every single day of the week"),
    ("how many hours of sleep does a teenager need on a school night",
     "how many hours of sleep does an adult need on a school night"),
    ("how much protein should a 70 kg man eat per day", "how much protein should a 90 kg man eat per day"),
    ("how much vitamin d do I need", "how much vitamin c do I need"),
    ("are squats good for building leg muscle", "are lunges good for building leg muscle"),
]


def distance(a: str, b: str) -> float:
    """Raw cosine distance between two normalized questions, via the collection."""
    cache.clear()
    cache._collection.add(ids=["probe"], documents=[cache.normalize(a)], metadatas=[{"created_at": 0.0}])
    d = cache._collection.query(query_texts=[cache.normalize(b)], n_results=1)["distances"][0][0]
    cache.clear()
    return d


@pytest.mark.parametrize(("cached", "asked"), SAME)
def test_rewordings_hit(cached, asked):
    assert cache.store(cached, ANSWER)
    hit = cache.lookup(asked)
    assert hit is not None, f"distance {distance(cached, asked):.3f}"
    assert hit.answer == ANSWER.answer
    assert hit.similarity >= 1 - settings.cache_distance_threshold


@pytest.mark.parametrize(("cached", "asked"), DIFFERENT)
def test_lookalikes_miss(cached, asked):
    assert cache.store(cached, ANSWER)
    assert cache.lookup(asked) is None, f"distance {distance(cached, asked):.3f}"


def test_guard_is_what_stops_close_lookalikes():
    # Closer than a genuine re-wording, so only the guard tells them apart.
    a = "should I stretch before lifting heavy weights at the gym"
    b = "should I not stretch before lifting heavy weights at the gym"
    assert distance(a, b) < settings.cache_distance_threshold
    assert not cache.same_question(cache.normalize(a), cache.normalize(b))


@pytest.mark.parametrize(
    ("a", "b", "same"),
    [
        ("how much sleep do adults need", "how much sleep does an adult need", True),
        ("what to eat before a workout", "what to eat after a workout", False),
        ("is it good", "is it not good", False),
        ("is it not bad", "is it not bad", True),
        ("protein for 70 kg", "protein for 80 kg", False),
        ("protein for men", "protein for women", False),
        ("tips for better sleep", "how to sleep better", True),
    ],
)
def test_same_question(a, b, same):
    assert cache.same_question(cache.normalize(a), cache.normalize(b)) is same


def test_normalize():
    assert cache.normalize("  How MUCH   water?!\n") == "how much water"
    assert cache.normalize("don't skip it") == "don't skip it"


def test_hit_returns_everything_stored():
    cache.store("How much water should I drink daily?", CachedAnswer("2 litres", "kb", ["a.pdf", "b.pdf"], ["f1"], 0.82))
    hit = cache.lookup("how much water should i drink daily")
    assert hit is not None
    assert (hit.answer, hit.answered_by, hit.sources, hit.followups, hit.confidence) == ("2 litres", "kb", ["a.pdf", "b.pdf"], ["f1"], 0.82)
    assert hit.similarity == pytest.approx(1.0, abs=1e-3)
    assert hit.cached_query == "how much water should i drink daily"


def test_none_confidence_round_trips():
    cache.store("tips for better sleep", ANSWER)
    assert cache.lookup("tips for better sleep").confidence is None


def test_empty_cache_and_empty_query_miss():
    assert cache.lookup("anything") is None
    cache.store("tips for better sleep", ANSWER)
    assert cache.lookup("   ") is None


def test_same_question_replaces_instead_of_duplicating():
    cache.store("How much water should I drink daily?", CachedAnswer("old", "faq"))
    cache.store("how much water should i drink daily", CachedAnswer("new", "faq"))
    assert cache.stats()["entries"] == 1
    assert cache.lookup("How much water should I drink daily").answer == "new"


def test_different_questions_are_kept_apart():
    cache.store("what to eat before a workout", CachedAnswer("before", "faq"))
    cache.store("what to eat after a workout", CachedAnswer("after", "faq"))
    assert cache.stats()["entries"] == 2
    assert cache.lookup("what to eat before a workout").answer == "before"
    assert cache.lookup("what to eat after a workout").answer == "after"


def test_empty_answer_is_not_stored():
    assert cache.store("tips for better sleep", CachedAnswer("  ", "faq")) is False
    assert cache.stats()["entries"] == 0


def test_expired_entry_misses_and_is_deleted(monkeypatch):
    cache.store("tips for better sleep", ANSWER)
    real_time = cache.time.time
    monkeypatch.setattr(cache.time, "time", lambda: real_time() + settings.cache_ttl_seconds + 1)
    assert cache.lookup("tips for better sleep") is None
    assert cache.stats()["entries"] == 0


def test_entry_just_inside_ttl_hits(monkeypatch):
    cache.store("tips for better sleep", ANSWER)
    real_time = cache.time.time
    monkeypatch.setattr(cache.time, "time", lambda: real_time() + settings.cache_ttl_seconds - 60)
    assert cache.lookup("tips for better sleep") is not None


def test_clear():
    cache.store("tips for better sleep", ANSWER)
    cache.store("benefits of strength training", ANSWER)
    assert cache.clear() == 2
    assert cache.stats()["entries"] == 0
    assert cache.lookup("tips for better sleep") is None


def test_stats_count_hits_and_misses():
    cache.store("tips for better sleep", ANSWER)
    cache.lookup("tips for better sleep")
    cache.lookup("tips for getting better sleep")
    cache.lookup("best exercise for weight gain")
    s = cache.stats()
    assert (s["entries"], s["hits"], s["misses"]) == (1, 2, 1)
    assert s["hit_rate"] == pytest.approx(2 / 3, abs=1e-3)
    assert s["enabled"] is True


def test_disabled_cache_does_nothing(monkeypatch):
    cache.store("tips for better sleep", ANSWER)
    monkeypatch.setattr(settings, "semantic_cache_enabled", False)
    assert cache.lookup("tips for better sleep") is None
    assert cache.store("benefits of cardio", ANSWER) is False
    monkeypatch.setattr(settings, "semantic_cache_enabled", True)
    assert cache.stats()["entries"] == 1


def test_failures_are_misses_not_errors(monkeypatch, caplog):
    cache.store("tips for better sleep", ANSWER)

    class Broken:
        def __getattr__(self, name):
            raise RuntimeError("chroma down")

    monkeypatch.setattr(cache, "_collection", Broken())
    assert cache.lookup("tips for better sleep") is None
    assert cache.store("benefits of cardio", ANSWER) is False
    assert cache.clear() == 0
    s = cache.stats()
    assert s["entries"] is None
    assert s["misses"] == 1
    assert "lookup failed" in caplog.text
