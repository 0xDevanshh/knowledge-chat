import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_user_id
from app.api.routes.conversations import MessageOut, message_out
from app.db.models import ChatMessageRecord
from app.db.session import get_db

logger = logging.getLogger("app.api.routes.messages")
router = APIRouter(prefix="/messages", tags=["messages"])


class FeedbackRequest(BaseModel):
    # Required (no default): send null explicitly to clear.
    feedback: Literal["up", "down"] | None


def get_owned_assistant_message(db: Session, message_id: str, user_id: str) -> ChatMessageRecord:
    """The assistant message if it's in one of user_id's conversations;
    otherwise 404 (missing, someone else's, or a user message all look the same)."""
    message = db.get(ChatMessageRecord, message_id)
    if message is None or message.role != "assistant" or message.conversation.user_id != user_id:
        raise HTTPException(status_code=404, detail="Message not found.")
    return message


@router.patch("/{message_id}/feedback", response_model=MessageOut)
def set_feedback(
    message_id: str,
    body: FeedbackRequest,
    user_id: str = Depends(get_user_id),
    db: Session = Depends(get_db),
) -> MessageOut:
    message = get_owned_assistant_message(db, message_id, user_id)
    message.feedback = body.feedback
    db.commit()
    logger.info("Feedback on message %s set to %s", message_id, body.feedback)
    return message_out(message)
