"""Test bootstrap: points every filesystem/DB/vector-store dependency at a
throwaway temp directory *before* any `app.*` module is imported, so tests
never touch the real `backend/chroma_data/`, `backend/knowledgebase/`, or a
real Postgres database.

Env vars must be set at module import time (not inside a fixture) because
`app/core/config.py` builds its `settings` singleton — and
`app/services/vectorstore/chroma_client.py` opens its persistent Chroma
client — the moment those modules are first imported, which for a fixture
would already be too late.
"""

import os
import shutil
import tempfile
from pathlib import Path

_TEST_ROOT = Path(tempfile.mkdtemp(prefix="knowledge_chat_kb_test_"))
os.environ["CHROMA_PERSIST_DIR"] = str(_TEST_ROOT / "chroma_data")
os.environ["KB_DATA_DIR"] = str(_TEST_ROOT / "knowledgebase")
os.environ["FAQ_DATA_DIR"] = str(_TEST_ROOT / "faq")
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_ROOT / 'test.db'}"
os.environ.setdefault("GROQ_API_KEY", "test-key")
# The KB router is off by default (settings.enable_kb_manager=False) and only
# mounted when this is true; force it on so the routes under test exist.
os.environ["ENABLE_KB_MANAGER"] = "true"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.models import ChatMessageRecord, Conversation, KnowledgeDocument, SupportTicket  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.services.cache import semantic_cache  # noqa: E402
from app.services.vectorstore.chroma_client import knowledge_base  # noqa: E402


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


_LLM_CALLERS = (
    "app.services.query_understanding",
    "app.services.chitchat",
    "app.services.followup",
    "app.services.synthesis",
    "app.services.retrieval.faq_relevance",
    "app.services.retrieval.confidence",
)


@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch):
    """Tests must never call Groq: any LLM call that a test didn't mock fails."""

    def refuse(*_args, **_kwargs):
        raise AssertionError("Unmocked LLM call in a test")

    for module in _LLM_CALLERS:
        monkeypatch.setattr(f"{module}.chat_completion", refuse)


@pytest.fixture(autouse=True)
def _isolated_kb_state():
    """Every test starts and ends with an empty KB registry, no chat history, tickets or cached answers,
    an empty Chroma knowledge_base collection, and an empty knowledgebase/
    folder, so tests never see data left behind by another test."""
    yield

    db = SessionLocal()
    try:
        db.query(KnowledgeDocument).delete()
        db.query(ChatMessageRecord).delete()
        db.query(Conversation).delete()
        db.query(SupportTicket).delete()
        db.commit()
    finally:
        db.close()

    existing_ids = knowledge_base.get()["ids"]
    if existing_ids:
        knowledge_base.delete(ids=existing_ids)

    semantic_cache.clear()
    semantic_cache.reset_stats()

    kb_dir = Path(os.environ["KB_DATA_DIR"])
    if kb_dir.exists():
        shutil.rmtree(kb_dir)


def pytest_sessionfinish(session, exitstatus):  # noqa: ARG001
    shutil.rmtree(_TEST_ROOT, ignore_errors=True)
