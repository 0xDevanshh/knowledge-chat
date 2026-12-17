"""Per-request timing buckets (milliseconds), for the /chat log line.

A request opens `request_timer()`; code anywhere below it adds to a bucket
with `timed("name")` or `count("name")`. With no timer open (scripts, tests
that call services directly) both are no-ops. The buckets live in one dict
held by a ContextVar, so threads that copy the context (LangGraph runs nodes
in a thread pool) add to the same dict.
"""

import time
from collections import defaultdict
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_current: ContextVar[dict[str, float] | None] = ContextVar("request_timings", default=None)


@contextmanager
def request_timer() -> Iterator[dict[str, float]]:
    buckets: dict[str, float] = defaultdict(float)
    token = _current.set(buckets)
    try:
        yield buckets
    finally:
        _current.reset(token)


@contextmanager
def timed(name: str) -> Iterator[None]:
    buckets = _current.get()
    if buckets is None:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        buckets[name] += (time.perf_counter() - started) * 1000


def count(name: str, n: int = 1) -> None:
    buckets = _current.get()
    if buckets is not None:
        buckets[name] += n
