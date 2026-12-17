import json
import logging
import time
from datetime import timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, StringConstraints
from sqlalchemy import insert, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_optional_user_id, get_user_id
from app.api.routes.conversations import get_owned_conversation
from app.api.routes.messages import get_owned_assistant_message
from app.core import timing
from app.core.config import settings
from app.db.models import ChatMessageRecord, Conversation, new_uuid, utc_now
from app.db.session import get_db
from app.services.llm import LLMRateLimitError
from app.services.pipeline import ChatResult, handle_message
from app.services.support import create_support_ticket

logger = logging.getLogger("app.api.routes.chat")
router = APIRouter(prefix="/chat", tags=["chat"])

HISTORY_LIMIT = 10
TITLE_MAX_CHARS = 40
LLM_LIMIT_MESSAGE = "The AI service has reached its usage limit. Please try again later."


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str
    conversation_id: str | None = None
    # Deprecated: the caller is identified by the X-User-Id header, and history
    # is loaded from the database. Kept so older clients still validate;
    # `history` is only used for a brand-new conversation (no conversation_id).
    user_id: str | None = None
    history: list[ChatMessage] = []


class ChatResponse(BaseModel):
    answer: str
    confidence: float | None = None
    escalated: bool
    # The original source (faq/kb), also on a cache hit.
    answered_by: Literal["faq", "kb"] | None = None
    # True when served from the semantic cache; similarity is 1 - cosine
    # distance between this question and the cached one.
    cached: bool = False
    cache_similarity: float | None = None
    support_email: str | None = None
    support_phone: str | None = None
    sources: list[str] = []
    followup_suggestions: list[str] = []
    conversation_id: str
    conversation_title: str
    message_id: str


def make_title(message: str) -> str:
    """The first message, whitespace-collapsed and cut to about 40 characters
    on a word boundary, with an ellipsis when shortened."""
    text = " ".join(message.split())
    if not text:
        return "New chat"
    if len(text) <= TITLE_MAX_CHARS:
        return text
    cut = text[: TITLE_MAX_CHARS + 1]
    space = cut.rfind(" ")
    # Only break at a space if it doesn't throw away most of the text
    # (e.g. one very long word).
    head = cut[:space] if space >= TITLE_MAX_CHARS // 2 else text[:TITLE_MAX_CHARS]
    return head.rstrip(" .,;:!?-") + "…"


def _load_owned_history(db: Session, conversation_id: str, user_id: str) -> list[dict]:
    """The last HISTORY_LIMIT messages of the caller's conversation, oldest
    first, in one query that also checks ownership; 404 if it isn't theirs."""
    rows = db.execute(
        select(ChatMessageRecord.role, ChatMessageRecord.content)
        .join(Conversation, Conversation.id == ChatMessageRecord.conversation_id)
        .where(ChatMessageRecord.conversation_id == conversation_id, Conversation.user_id == user_id)
        .order_by(ChatMessageRecord.created_at.desc())
        .limit(HISTORY_LIMIT)
    ).all()
    if not rows:
        # Saved chats always have messages, so this is normally a 404; the
        # lookup tells a missing chat from an (unexpected) empty one.
        get_owned_conversation(db, conversation_id, user_id)
    return [{"role": role, "content": content} for role, content in reversed(rows)]


def _save_exchange(
    db: Session, request: ChatRequest, user_id: str, result: ChatResult
) -> tuple[str, str, str]:
    """Save the question and answer (and create or touch the conversation) in
    one transaction: two statements and one commit, with no reloads.

    Returns (conversation_id, conversation_title, assistant_message_id)."""
    asked_at = utc_now()
    # Distinct timestamps keep the pair in order when sorted by created_at.
    answered_at = asked_at + timedelta(microseconds=1)

    if request.conversation_id:
        conversation_id = request.conversation_id
        # Touching the row doubles as the ownership re-check: the chat may
        # have been deleted while the answer was generated.
        title = db.execute(
            update(Conversation)
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            .values(updated_at=answered_at)
            .returning(Conversation.title)
        ).scalar_one_or_none()
        if title is None:
            db.rollback()
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        conversation_id, title = new_uuid(), make_title(request.message)
        db.execute(
            insert(Conversation).values(
                id=conversation_id, user_id=user_id, title=title, created_at=asked_at, updated_at=answered_at
            )
        )

    message_id = new_uuid()
    # Core (table) insert: the ORM's bulk insert drops None values, which
    # would split the rows into separate statements.
    db.execute(
        insert(ChatMessageRecord.__table__),
        [
            {
                # Same keys in both rows, so they go out as one batched INSERT.
                "id": new_uuid(), "conversation_id": conversation_id, "role": "user",
                "content": request.message, "answered_by": None, "confidence": None,
                "escalated": False, "sources_json": "[]",
                "followups_json": "[]", "cached": False, "created_at": asked_at,
            },
            {
                "id": message_id, "conversation_id": conversation_id, "role": "assistant",
                "content": result.answer, "answered_by": result.answered_by,
                "confidence": result.confidence, "escalated": result.escalated,
                "sources_json": json.dumps(result.sources),
                "followups_json": json.dumps(result.followup_suggestions),
                "cached": result.cached, "created_at": answered_at,
            },
        ],
    )
    db.commit()
    return conversation_id, title, message_id


@router.post("", response_model=ChatResponse)
def post_chat(
    request: ChatRequest,
    user_id: str = Depends(get_user_id),
    db: Session = Depends(get_db),
) -> ChatResponse:
    with timing.request_timer() as timings:
        started = time.perf_counter()
        response, cached = _post_chat(request, user_id, db)
        total_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "Chat timing: cache=%s total_ms=%.0f pipeline_ms=%.0f cache_lookup_ms=%.0f db_ms=%.0f db_queries=%d",
        "hit" if cached else "miss", total_ms, timings["pipeline"], timings["cache_lookup"],
        timings["db"], timings["db_queries"],
    )
    return response


def _post_chat(request: ChatRequest, user_id: str, db: Session) -> tuple[ChatResponse, bool]:
    logger.info(
        "Received POST /chat request. User ID: %s, conversation: %s, message length: %d characters",
        user_id, request.conversation_id or "new", len(request.message),
    )

    with timing.timed("db"):
        if request.conversation_id:
            # 404 up front, before spending an LLM call on someone else's chat.
            history = _load_owned_history(db, request.conversation_id, user_id)
        else:
            history = [{"role": m.role, "content": m.content} for m in request.history][-HISTORY_LIMIT:]

    try:
        with timing.timed("pipeline"):
            result = handle_message(db, user_id, request.message, history)
    except LLMRateLimitError as e:
        logger.warning(
            "LLM rate limit or quota reached for User ID: %s (retry_after=%s)", user_id, e.retry_after,
        )
        headers = {"Retry-After": str(e.retry_after)} if e.retry_after is not None else None
        raise HTTPException(503, LLM_LIMIT_MESSAGE, headers=headers) from None
    except Exception as e:
        logger.error("Exception occurred while handling chat message for User ID: %s: %s", user_id, str(e), exc_info=True)
        raise

    # Nothing is saved until the answer exists, so a failed request leaves no
    # half-written conversation behind and a retry starts clean.
    with timing.timed("db"):
        conversation_id, conversation_title, message_id = _save_exchange(db, request, user_id, result)

    logger.info(
        "Successfully processed message for User ID: %s. conversation=%s answered_by=%s confidence=%s "
        "escalated=%s cache=%s",
        user_id, conversation_id, result.answered_by, result.confidence, result.escalated,
        "hit" if result.cached else "miss",
    )
    response = ChatResponse(
        answer=result.answer,
        confidence=result.confidence,
        escalated=result.escalated,
        answered_by=result.answered_by,
        cached=result.cached,
        cache_similarity=result.cache_similarity,
        support_email=settings.support_email if result.escalated else None,
        support_phone=settings.support_phone if result.escalated else None,
        sources=result.sources,
        followup_suggestions=result.followup_suggestions,
        conversation_id=conversation_id,
        conversation_title=conversation_title,
        message_id=message_id,
    )
    return response, result.cached


class FeedbackTicketRequest(BaseModel):
    query: str
    draft_answer: str | None = None
    # The disliked answer, so the ticket links back to it.
    message_id: str | None = None
    # Optional "What went wrong?" text from the user.
    comment: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] | None = None
    # Deprecated: use the X-User-Id header. Still accepted when the header is absent.
    user_id: str | None = None


class FeedbackTicketResponse(BaseModel):
    ticket_id: str
    support_email: str
    support_phone: str


@router.post("/feedback/ticket", response_model=FeedbackTicketResponse)
def post_feedback_ticket(
    request: FeedbackTicketRequest,
    header_user_id: str | None = Depends(get_optional_user_id),
    db: Session = Depends(get_db),
) -> FeedbackTicketResponse:
    """Creates a support ticket from a user's negative feedback on an answer.

    Independent of the LangGraph escalation path (Layer 3) — this fires from
    the frontend's thumbs-down prompt, not from a low-confidence KB answer, so
    it always carries confidence=0.0 and its own reason tag.
    """
    user_id = header_user_id or (request.user_id or "").strip()
    if not user_id:
        raise HTTPException(status_code=400, detail="Missing X-User-Id header.")
    logger.info("Received POST /chat/feedback/ticket request. User ID: %s, message: %s", user_id, request.message_id)

    if request.message_id:
        # Only the user's own answers can be linked (404 otherwise).
        get_owned_assistant_message(db, request.message_id, user_id)

    ticket = create_support_ticket(
        db,
        user_id,
        request.query,
        draft_answer=request.draft_answer,
        confidence=0.0,
        intent=None,
        entities=None,
        escalation_reason="user_feedback_negative",
        message_id=request.message_id,
        user_comment=request.comment or None,
    )
    return FeedbackTicketResponse(
        ticket_id=str(ticket.id),
        support_email=settings.support_email,
        support_phone=settings.support_phone,
    )
