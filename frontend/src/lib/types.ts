// Wire types mirror the Pydantic models in backend/app/api/routes/chat.py.
// Keep them in sync when the backend changes.

export type ChatRole = "user" | "assistant";

export type AnsweredBy = "faq" | "kb" | null;

export interface ChatHistoryItem {
  role: ChatRole;
  content: string;
}

export interface ChatRequest {
  user_id: string;
  message: string;
  history: ChatHistoryItem[];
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
}

export interface TicketRequest {
  user_id: string;
  query: string;
  draft_answer?: string | null;
}

export interface TicketResponse {
  ticket_id: string;
  support_email: string;
  support_phone: string;
}

export interface HealthResponse {
  status: string;
}

// Frontend-only types (persisted to localStorage).

export type Feedback = "up" | "down" | null;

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
}

export interface Conversation {
  id: string;
  title: string;
  messages: Message[];
  /** Epoch milliseconds. */
  createdAt: number;
  /** Epoch milliseconds. */
  updatedAt: number;
}
