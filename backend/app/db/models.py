import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


def utc_now() -> datetime:
    """Timezone-aware UTC now (datetime.utcnow is deprecated and naive)."""
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class SupportTicket(Base):
    __tablename__ = "support_tickets"

    # Generic Uuid: native UUID on Postgres (same schema as before), CHAR(32) on SQLite.
    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[str] = mapped_column(String, nullable=False)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    draft_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    intent: Mapped[str | None] = mapped_column(String, nullable=True)
    entities_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    escalation_reason: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, default="open")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    # Added after the table first shipped (see app/db/migrations.py). The
    # disliked answer this ticket came from, if any; deliberately not a foreign
    # key, so the ticket survives the chat being deleted.
    message_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    user_comment: Mapped[str | None] = mapped_column(Text, nullable=True)


class KnowledgeDocument(Base):
    """Registry row for one uploaded knowledge-base document.

    This is the source of truth for the knowledge-base API (status/chunk counts
    survive a backend restart, unlike an in-memory dict). `id` doubles as the
    stable `document_id` tag stamped on every Chroma chunk this document
    produced, so it never changes across re-indexing — that's what makes
    "delete/re-index this document's vectors only" possible.

    Uses a plain `String` id so this table also works against SQLite in tests
    without a running Postgres instance.
    """

    __tablename__ = "knowledge_documents"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=lambda: uuid.uuid4().hex)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    stored_filename: Mapped[str] = mapped_column(String, nullable=False)
    category: Mapped[str] = mapped_column(String, nullable=False)
    relative_path: Mapped[str] = mapped_column(String, nullable=False)
    file_type: Mapped[str] = mapped_column(String, nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String, default="processing")  # processing | indexed | failed
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, onupdate=utc_now)


# Chat history. Portable column types only (string UUIDs, JSON stored as
# text) so the same models run on Neon Postgres and on SQLite in tests.


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    # Set explicitly when a message is added (not on rename), so the sidebar
    # orders chats by last activity.
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    # ORM-level cascade as well as ON DELETE CASCADE: SQLite doesn't enforce
    # foreign keys unless asked to, so the ORM does the deleting there.
    messages: Mapped[list["ChatMessageRecord"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessageRecord.created_at",
    )


class ChatMessageRecord(Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False)
    answered_by: Mapped[str | None] = mapped_column(String(16), nullable=True)  # faq | kb | None
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    escalated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    sources_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    followups_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    feedback: Mapped[str | None] = mapped_column(String(8), nullable=True)  # up | down | None
    # True when the answer was served from the semantic cache. Nullable so the
    # startup migration can add it to existing tables; NULL reads as False.
    cached: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
