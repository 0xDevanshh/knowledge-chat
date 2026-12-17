import type {
  ChatRequest,
  ChatResponse,
  ConversationDetail,
  ConversationSummary,
  Feedback,
  HealthResponse,
  MessageRecord,
  TicketRequest,
  TicketResponse,
} from "@/lib/types";
import { getUserId } from "@/lib/user-id";

// Must be a literal `process.env.NEXT_PUBLIC_*` access so Next.js inlines it
// into the client bundle at build time.
export const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_BASE_URL || "http://127.0.0.1:8000"
).replace(/\/+$/, "");

const CHAT_TIMEOUT_MS = 60_000;
const HEALTH_TIMEOUT_MS = 5_000;
const DEFAULT_TIMEOUT_MS = 60_000;
const CONVERSATIONS_TIMEOUT_MS = 15_000;

/**
 * Every failure from `request()` except a caller-initiated abort.
 * `status` is the HTTP status, or 0 when no response arrived
 * (network error, CORS failure, or timeout).
 */
export class ApiError extends Error {
  readonly status: number;
  readonly timedOut: boolean;

  constructor(status: number, message: string, options?: { timedOut?: boolean; cause?: unknown }) {
    super(message, { cause: options?.cause });
    this.name = "ApiError";
    this.status = status;
    this.timedOut = options?.timedOut ?? false;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

/** FastAPI sends `{detail: string}` for HTTPException and
 *  `{detail: [{loc, msg, type}, ...]}` for request validation errors. */
function detailMessage(body: unknown): string | null {
  if (!isRecord(body)) return null;
  const { detail } = body;

  if (typeof detail === "string" && detail.trim()) return detail;

  if (Array.isArray(detail)) {
    const parts = detail
      .map((item: unknown) => {
        if (!isRecord(item) || typeof item.msg !== "string") return null;
        const loc = Array.isArray(item.loc)
          ? (item.loc as unknown[]).filter((p) => p !== "body").map(String).join(".")
          : "";
        return loc ? `${loc}: ${item.msg}` : item.msg;
      })
      .filter((part): part is string => part !== null);
    if (parts.length) return parts.join("; ");
  }

  return null;
}

async function errorFromResponse(res: Response): Promise<ApiError> {
  const text = await res.text().catch(() => "");
  let message: string | null = null;
  try {
    message = detailMessage(JSON.parse(text) as unknown);
  } catch {
    // Not JSON — e.g. a plain-text "Internal Server Error" from an unhandled exception.
  }
  if (!message) {
    message =
      res.status >= 500
        ? "The server ran into a problem. Please try again."
        : `Request failed (${res.status}${res.statusText ? ` ${res.statusText}` : ""}).`;
  }
  return new ApiError(res.status, message);
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, signal, timeoutMs = DEFAULT_TIMEOUT_MS } = options;

  // One controller aborts the fetch on either a timeout or the caller's signal.
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onCallerAbort = () => controller.abort(signal?.reason);
  if (signal?.aborted) onCallerAbort();
  else signal?.addEventListener("abort", onCallerAbort, { once: true });

  try {
    let res: Response;
    try {
      res = await fetch(`${API_BASE_URL}${path}`, {
        method,
        headers: {
          Accept: "application/json",
          // Identifies this browser's chats; required by every chat endpoint.
          "X-User-Id": getUserId(),
          ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        },
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: controller.signal,
        // Renames and deletes update the UI optimistically, so they must
        // finish even if the user reloads or leaves right after.
        keepalive: method === "PATCH" || method === "DELETE",
      });
    } catch (err) {
      if (timedOut) {
        throw new ApiError(0, "The server took too long to respond. Please try again.", { timedOut: true, cause: err });
      }
      // Caller cancelled: rethrow the AbortError untouched so callers can ignore it.
      if (signal?.aborted) throw err;
      throw new ApiError(0, "Can't reach the server. Check your connection and try again.", { cause: err });
    }

    if (!res.ok) throw await errorFromResponse(res);
    // No Content (e.g. DELETE).
    if (res.status === 204) return undefined as T;

    try {
      const data: unknown = await res.json();
      // Trusted backend contract; no runtime schema validation.
      return data as T;
    } catch (err) {
      if (timedOut) {
        throw new ApiError(0, "The server took too long to respond. Please try again.", { timedOut: true, cause: err });
      }
      if (signal?.aborted) throw err;
      throw new ApiError(res.status, "The server sent an unreadable response.", { cause: err });
    }
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onCallerAbort);
  }
}

/** Returns true if the caller cancelled the request (not a timeout or network failure). */
export function isAbortError(err: unknown): boolean {
  return err instanceof DOMException && err.name === "AbortError";
}

export function checkHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return request<HealthResponse>("/health", { signal, timeoutMs: HEALTH_TIMEOUT_MS });
}

export function sendChatMessage(req: ChatRequest, signal?: AbortSignal): Promise<ChatResponse> {
  return request<ChatResponse>("/chat", { method: "POST", body: req, signal, timeoutMs: CHAT_TIMEOUT_MS });
}

export function createSupportTicket(req: TicketRequest): Promise<TicketResponse> {
  return request<TicketResponse>("/chat/feedback/ticket", {
    method: "POST",
    body: req,
    timeoutMs: CONVERSATIONS_TIMEOUT_MS,
  });
}

/** Thumbs up/down on an assistant message; null clears it. */
export function setMessageFeedback(messageId: string, feedback: Feedback): Promise<MessageRecord> {
  return request<MessageRecord>(`/messages/${encodeURIComponent(messageId)}/feedback`, {
    method: "PATCH",
    body: { feedback },
    timeoutMs: CONVERSATIONS_TIMEOUT_MS,
  });
}

export function listConversations(signal?: AbortSignal): Promise<ConversationSummary[]> {
  return request<ConversationSummary[]>("/conversations", { signal, timeoutMs: CONVERSATIONS_TIMEOUT_MS });
}

export function getConversation(id: string, signal?: AbortSignal): Promise<ConversationDetail> {
  return request<ConversationDetail>(`/conversations/${encodeURIComponent(id)}`, {
    signal,
    timeoutMs: CONVERSATIONS_TIMEOUT_MS,
  });
}

export function renameConversation(id: string, title: string): Promise<ConversationSummary> {
  return request<ConversationSummary>(`/conversations/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: { title },
    timeoutMs: CONVERSATIONS_TIMEOUT_MS,
  });
}

export function deleteConversation(id: string): Promise<void> {
  return request<void>(`/conversations/${encodeURIComponent(id)}`, {
    method: "DELETE",
    timeoutMs: CONVERSATIONS_TIMEOUT_MS,
  });
}
