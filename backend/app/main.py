import logging
import time
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.cache import router as cache_router
from app.api.routes.chat import router as chat_router
from app.api.routes.conversations import router as conversations_router
from app.api.routes.messages import router as messages_router
from app.api.routes.knowledge_base import router as kb_router
from app.core.config import settings
from app.db.migrations import add_missing_columns
from app.db.session import Base, engine
from app.services.vectorstore.chroma_client import warm_up_embeddings
from app.db import models  # noqa: F401 (registers every model on Base.metadata)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("app.main")
logger.info("Initializing Knowledge Chat backend application...")

app = FastAPI(title="Knowledge Chat")

# Create missing tables. An unreachable database must not stop the app from
# starting (health checks and FAQ/KB answers still work), but say so clearly.
# Only the exception type is logged: driver messages can include connection
# details from DATABASE_URL.
try:
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    logger.info("Database ready (%s).", engine.dialect.name)
except Exception as e:
    logger.error(
        "DATABASE UNREACHABLE (%s): tables were not created. Chat history and support tickets "
        "will fail until the database is reachable. Check DATABASE_URL in backend/.env.",
        type(e).__name__,
    )

# Load the embedding model at startup rather than on the first request. A
# failure here only costs that first request the load time.
try:
    started = time.perf_counter()
    warm_up_embeddings()
    logger.info("Embedding model loaded in %.0f ms.", (time.perf_counter() - started) * 1000)
except Exception:
    logger.exception("Embedding model warm-up failed; it will load on first use.")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(conversations_router)
app.include_router(messages_router)
if settings.enable_kb_manager:
    app.include_router(kb_router)
    app.include_router(cache_router)
else:
    logger.info("Knowledge-base manager and cache admin APIs disabled (ENABLE_KB_MANAGER=false)")


@app.get("/health")
def health() -> dict[str, str]:
    logger.info("Received request on /health endpoint")
    return {"status": "ok"}
