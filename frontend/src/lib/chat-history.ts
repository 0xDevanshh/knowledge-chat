import type { ChatHistoryItem, Message } from "@/lib/types";

/**
 * The last `limit` messages as `{role, content}` for the backend's `history`.
 * Content is sent verbatim: the backend detects its own follow-up prompts by
 * matching their text in earlier assistant messages, so it must not be edited.
 * Pass the conversation *before* the message being sent.
 */
export function toHistory(messages: readonly Message[], limit = 10): ChatHistoryItem[] {
  if (limit <= 0) return [];
  return messages
    .filter((m) => m.content.trim() !== "")
    .slice(-limit)
    .map(({ role, content }) => ({ role, content }));
}
