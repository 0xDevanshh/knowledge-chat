import json
import logging
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_user_id
from app.core.config import settings
from app.db.models import ChatMessageRecord, Conversation
from app.db.session import get_db

logger = logging.getLogger("app.api.routes.conversations")
router = APIRouter(prefix="/conversations", tags=["conversations"])

MAX_CONVERSATIONS = 100


class ConversationSummary(BaseModel):
    id: str
    title: str
    updated_at: datetime


class MessageOut(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    answered_by: Literal["faq", "kb"] | None = None
    confidence: float | None = None
    escalated: bool = False
    support_email: str | None = None
    support_phone: str | None = None
    sources: list[str] = []
    followup_suggestions: list[str] = []
    feedback: Literal["up", "down"] | None = None
    cached: bool = False
    created_at: datetime


class ConversationDetail(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: list[MessageOut]


class RenameRequest(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


def as_utc(value: datetime) -> datetime:
    """SQLite hands back naive datetimes; everything is stored as UTC."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def _json_list(raw: str | None) -> list[str]:
    try:
        value = json.loads(raw or "[]")
    except ValueError:
        return []
    return [str(v) for v in value] if isinstance(value, list) else []


def message_out(m: ChatMessageRecord) -> MessageOut:
    return MessageOut(
        id=m.id,
        role=m.role,
        content=m.content,
        answered_by=m.answered_by,
        confidence=m.confidence,
        escalated=bool(m.escalated),
        support_email=settings.support_email if m.escalated else None,
        support_phone=settings.support_phone if m.escalated else None,
        sources=_json_list(m.sources_json),
        followup_suggestions=_json_list(m.followups_json),
        feedback=m.feedback,
        cached=bool(m.cached),
        created_at=as_utc(m.created_at),
    )


def get_owned_conversation(db: Session, conversation_id: str, user_id: str) -> Conversation:
    """The conversation if it exists and belongs to user_id; otherwise 404
    (another user's chat is indistinguishable from a missing one)."""
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.user_id != user_id:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return conversation


@router.get("", response_model=list[ConversationSummary])
def list_conversations(
    user_id: str = Depends(get_user_id), db: Session = Depends(get_db)
) -> list[ConversationSummary]:
    rows = db.scalars(
        select(Conversation)
        .where(Conversation.user_id == user_id)
        .order_by(Conversation.updated_at.desc(), Conversation.created_at.desc())
        .limit(MAX_CONVERSATIONS)
    ).all()
    return [ConversationSummary(id=c.id, title=c.title, updated_at=as_utc(c.updated_at)) for c in rows]


@router.get("/{conversation_id}", response_model=ConversationDetail)
def get_conversation(
    conversation_id: str, user_id: str = Depends(get_user_id), db: Session = Depends(get_db)
) -> ConversationDetail:
    c = get_owned_conversation(db, conversation_id, user_id)
    return ConversationDetail(
        id=c.id,
        title=c.title,
        created_at=as_utc(c.created_at),
        updated_at=as_utc(c.updated_at),
        messages=[message_out(m) for m in c.messages],
    )


@router.patch("/{conversation_id}", response_model=ConversationSummary)
def rename_conversation(
    conversation_id: str,
    body: RenameRequest,
    user_id: str = Depends(get_user_id),
    db: Session = Depends(get_db),
) -> ConversationSummary:
    c = get_owned_conversation(db, conversation_id, user_id)
    c.title = body.title  # updated_at is left alone: renaming doesn't reorder the list
    db.commit()
    return ConversationSummary(id=c.id, title=c.title, updated_at=as_utc(c.updated_at))


@router.delete("/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: str, user_id: str = Depends(get_user_id), db: Session = Depends(get_db)
) -> Response:
    c = get_owned_conversation(db, conversation_id, user_id)
    db.delete(c)  # messages go with it (ORM cascade + ON DELETE CASCADE)
    db.commit()
    logger.info("Deleted conversation %s", conversation_id)
    return Response(status_code=204)
