// Wire types mirror the Pydantic models in backend/app/api/routes/chat.py and
// conversations.py. Keep them in sync when the backend changes.

export type ChatRole = "user" | "assistant";

export type AnsweredBy = "faq" | "kb" | null;

export interface ChatHistoryItem {
  role: ChatRole;
  content: string;
}

export interface ChatRequest {
  message: string;
  /** Omit to start a new conversation; the response carries its id. */
  conversation_id?: string | null;
  /** Only read by the backend for a new conversation; otherwise history comes from the database. */
  history?: ChatHistoryItem[];
}

export interface ChatResponse {
  answer: string;
  confidence: number | null;
  escalated: boolean;
  answered_by: AnsweredBy;
  support_email: string | null;
  support_phone: string | null;
  sources: string[];
  followup_suggestions: string[];
  /** Served from the semantic cache; `answered_by` keeps the original source. */
  cached: boolean;
  /** 0–1 match between this question and the cached one; null on a miss. */
  cache_similarity: number | null;
  conversation_id: string;
  conversation_title: string;
  /** Id of the saved assistant message. */
  message_id: string;
}

export interface ConversationSummary {
  id: string;
  title: string;
  /** ISO 8601, UTC. */
  updated_at: string;
}

export interface MessageRecord {
  id: string;
  role: ChatRole;
  content: string;
  answered_by: AnsweredBy;
  confidence: number | null;
  escalated: boolean;
  support_email: string | null;
  support_phone: string | null;
  sources: string[];
  followup_suggestions: string[];
  feedback: Feedback;
  /** Served from the semantic cache (the similarity isn't saved). */
  cached: boolean;
  /** ISO 8601, UTC. */
  created_at: string;
}

export interface ConversationDetail {
  id: string;
  title: string;
  created_at: string;
  updated_at: string;
  messages: MessageRecord[];
}

export interface TicketRequest {
  query: string;
  draft_answer?: string | null;
  /** The disliked answer the ticket is about. */
  message_id?: string | null;
  /** Optional "What went wrong?" text (max 2000 characters). */
  comment?: string | null;
}

export interface TicketResponse {
  ticket_id: string;
  support_email: string;
  support_phone: string;
}

export interface HealthResponse {
  status: string;
}

export type Feedback = "up" | "down" | null;

// Frontend-only types.

export interface Message {
  id: string;
  role: ChatRole;
  content: string;
  /** Epoch milliseconds. */
  createdAt: number;
  answeredBy?: AnsweredBy;
  sources?: string[];
  followups?: string[];
  escalated?: boolean;
  supportEmail?: string | null;
  supportPhone?: string | null;
  confidence?: number | null;
  feedback?: Feedback;
  cached?: boolean;
  /** 0–1; only known for answers received in this tab. */
  cacheSimilarity?: number | null;
}

/** One row in the sidebar's history list. */
export interface ConversationItem {
  /** Stable client key. Equals `id` for chats loaded from the server; a
   *  temporary key for a chat started in this tab (kept after it gets an id
   *  so the row isn't remounted). */
  key: string;
  /** Server id, or null while a new chat's first answer is pending. */
  id: string | null;
  title: string;
  /** Epoch milliseconds of the last message. */
  updatedAt: number;
}
