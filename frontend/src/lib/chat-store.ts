import { toast } from "sonner";

import {
  ApiError,
  deleteConversation,
  getConversation,
  isAbortError,
  listConversations,
  renameConversation,
  sendChatMessage,
  setMessageFeedback,
} from "@/lib/api";
import { toHistory } from "@/lib/chat-history";
import { connection } from "@/lib/connection";
import { makeTitle } from "@/lib/conversation-title";
import { createId } from "@/lib/id";
import type { ChatResponse, ConversationItem, Feedback, Message, MessageRecord } from "@/lib/types";

export type ChatStatus = "loading" | "ready" | "not-found" | "error";

export interface ChatState {
  /** Store key: a server id, or a temporary key for a chat started in this tab. */
  key: string;
  /** Server id; null until a new chat's first answer arrives. */
  conversationId: string | null;
  title: string | null;
  messages: Message[];
  status: ChatStatus;
  /** A request for this chat is in flight. */
  isSending: boolean;
  /** Id of the user message whose request failed (it has no reply yet). */
  failedMessageId: string | null;
  /** What to show for that failure, when it's more specific than the generic
   *  error line (e.g. the AI service's usage limit). */
  failedReason: string | null;
}

export interface StoreState {
  listStatus: "loading" | "ready" | "error";
  /** Sidebar rows, most recently active first. */
  items: ConversationItem[];
  chats: Record<string, ChatState>;
  /** Server id → temporary key, for chats started in this tab. */
  aliases: Record<string, string>;
  /** Key of the chat shown at "/". */
  draftKey: string;
}

/** 503 means the AI service hit its usage limit; the backend's message says
 *  so plainly. Other failures keep the generic line. */
function failureReason(err: unknown): string | null {
  return err instanceof ApiError && err.status === 503 ? err.message : null;
}

function emptyChat(key: string, conversationId: string | null, status: ChatStatus = "ready"): ChatState {
  return { key, conversationId, title: null, messages: [], status, isSending: false, failedMessageId: null, failedReason: null };
}

function fromRecord(m: MessageRecord): Message {
  return {
    id: m.id,
    role: m.role,
    content: m.content,
    createdAt: Date.parse(m.created_at),
    answeredBy: m.answered_by,
    sources: m.sources,
    followups: m.followup_suggestions,
    escalated: m.escalated,
    supportEmail: m.support_email,
    supportPhone: m.support_phone,
    confidence: m.confidence,
    feedback: m.feedback,
    cached: m.cached ?? false,
  };
}

function toAssistantMessage(res: ChatResponse): Message {
  return {
    id: res.message_id,
    role: "assistant",
    content: res.answer,
    createdAt: Date.now(),
    answeredBy: res.answered_by,
    sources: res.sources,
    followups: res.followup_suggestions,
    escalated: res.escalated,
    supportEmail: res.support_email,
    supportPhone: res.support_phone,
    confidence: res.confidence,
    feedback: null,
    cached: res.cached ?? false,
    cacheSimilarity: res.cache_similarity ?? null,
  };
}

/** Keys for chats started in this tab. Deterministic (not random) so the
 *  store can be created during prerendering; only unique within the tab. */
let draftCounter = 0;
const nextDraftKey = () => `draft-${++draftCounter}`;

const byRecency = (a: ConversationItem, b: ConversationItem) => b.updatedAt - a.updatedAt;

/**
 * Client-side state for chat history: the sidebar list and every chat opened
 * in this tab. Lives above the routes, so a request keeps running when the
 * user switches chats and its answer lands in the chat it was asked in.
 * Read it with useSyncExternalStore (see ConversationsProvider).
 */
export class ChatStore {
  private state: StoreState = {
    listStatus: "loading",
    items: [],
    chats: {},
    aliases: {},
    draftKey: nextDraftKey(),
  };
  private listeners = new Set<() => void>();
  private controllers = new Map<string, AbortController>();
  /** Keys of chats deleted in this tab; late answers for them are dropped. */
  private deleted = new Set<string>();
  private listRequested = false;
  /** Per-message chain of feedback requests, so they reach the server in click order. */
  private feedbackQueue = new Map<string, Promise<unknown>>();

  // --- useSyncExternalStore plumbing ---------------------------------------

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  getSnapshot = () => this.state;

  private set(update: (s: StoreState) => Partial<StoreState>) {
    this.state = { ...this.state, ...update(this.state) };
    for (const listener of this.listeners) listener();
  }

  private patchChat(key: string, patch: Partial<ChatState>) {
    this.set((s) => {
      const chat = s.chats[key];
      return chat ? { chats: { ...s.chats, [key]: { ...chat, ...patch } } } : {};
    });
  }

  private patchItem(key: string, patch: Partial<ConversationItem>) {
    this.set((s) => ({ items: s.items.map((i) => (i.key === key ? { ...i, ...patch } : i)) }));
  }

  /** Store key for a server id (a chat started in this tab keeps its temporary key). */
  keyFor(state: StoreState, conversationId: string): string {
    return state.aliases[conversationId] ?? conversationId;
  }

  // --- sidebar list ----------------------------------------------------------

  loadList = () => {
    if (this.listRequested) return;
    this.listRequested = true;
    this.set(() => ({ listStatus: "loading" }));

    listConversations().then(
      (rows) =>
        this.set((s) => {
          // Rows added in this tab while the list loaded win over the server's copy.
          const local = new Set(s.items.map((i) => i.id).filter(Boolean));
          const fromServer = rows
            .filter((r) => !local.has(r.id) && !this.deleted.has(this.keyFor(s, r.id)))
            .map((r) => ({ key: r.id, id: r.id, title: r.title, updatedAt: Date.parse(r.updated_at) }));
          return { listStatus: "ready", items: [...s.items, ...fromServer].sort(byRecency) };
        }),
      (err: unknown) => {
        console.error("Loading chats failed:", err);
        this.listRequested = false;
        this.set(() => ({ listStatus: "error" }));
      },
    );
  };

  // --- opening chats -----------------------------------------------------------

  /** Load a saved chat unless it's already loaded or loading. */
  ensureChat = (conversationId: string) => {
    const key = this.keyFor(this.state, conversationId);
    const existing = this.state.chats[key];
    if (existing && existing.status !== "error") return;

    this.set((s) => ({ chats: { ...s.chats, [key]: emptyChat(key, conversationId, "loading") } }));

    getConversation(conversationId).then(
      (c) => {
        const chat = this.state.chats[key];
        // Deleted, or a message was sent meanwhile: don't clobber it.
        if (!chat || chat.status !== "loading") return;
        this.patchChat(key, { status: "ready", title: c.title, messages: c.messages.map(fromRecord) });
        this.patchItem(key, { title: c.title });
      },
      (err: unknown) => {
        const notFound = err instanceof ApiError && err.status === 404;
        if (!notFound) console.error("Loading chat failed:", err);
        this.patchChat(key, { status: notFound ? "not-found" : "error" });
        // Gone on the server (e.g. deleted in another tab): drop its row too.
        if (notFound) this.set((s) => ({ items: s.items.filter((i) => i.key !== key) }));
      },
    );
  };

  /** Show an empty chat at "/" (keeps the current draft if nothing was sent in it). */
  newChat = () => {
    const draft = this.state.chats[this.state.draftKey];
    if (draft && draft.messages.length > 0) this.set(() => ({ draftKey: nextDraftKey() }));
  };

  /** Show a new chat that is still waiting for its first answer (it has no URL yet). */
  openDraft = (key: string) => {
    this.set(() => ({ draftKey: key }));
  };

  // --- sending -----------------------------------------------------------------

  /** `conversationId` is the chat in the URL; undefined means the draft at "/". */
  send = (conversationId: string | undefined, text: string) => {
    const content = text.trim();
    if (!content) return;
    const key = conversationId ? this.keyFor(this.state, conversationId) : this.state.draftKey;
    const chat = this.state.chats[key] ?? emptyChat(key, conversationId ?? null);
    if (chat.isSending || chat.status === "loading") return;

    const userMessage: Message = { id: createId(), role: "user", content, createdAt: Date.now() };
    this.set((s) => {
      const items =
        chat.conversationId === null && !s.items.some((i) => i.key === key)
          ? // New chat: show it in the sidebar straight away.
            [{ key, id: null, title: makeTitle(content), updatedAt: Date.now() }, ...s.items]
          : s.items;
      return { items, chats: { ...s.chats, [key]: { ...chat, messages: [...chat.messages, userMessage] } } };
    });
    void this.request(key, userMessage);
  };

  retry = (conversationId: string | undefined) => {
    const key = conversationId ? this.keyFor(this.state, conversationId) : this.state.draftKey;
    const chat = this.state.chats[key];
    if (!chat || chat.isSending || !chat.failedMessageId) return;
    const message = chat.messages.find((m) => m.id === chat.failedMessageId);
    if (message) void this.request(key, message);
  };

  stop = (conversationId: string | undefined) => {
    const key = conversationId ? this.keyFor(this.state, conversationId) : this.state.draftKey;
    this.controllers.get(key)?.abort();
  };

  private async request(key: string, userMessage: Message) {
    const chat = this.state.chats[key];
    if (!chat) return;
    const controller = new AbortController();
    this.controllers.set(key, controller);
    this.patchChat(key, { isSending: true, failedMessageId: null, failedReason: null });

    const index = chat.messages.findIndex((m) => m.id === userMessage.id);
    try {
      const res = await sendChatMessage(
        chat.conversationId
          ? { message: userMessage.content, conversation_id: chat.conversationId }
          : // Not saved yet (e.g. the first answer was stopped): send what's on screen.
            { message: userMessage.content, history: toHistory(chat.messages.slice(0, index)) },
        controller.signal,
      );
      if (this.deleted.has(key)) return;

      const now = Date.now();
      this.set((s) => {
        const current = s.chats[key];
        if (!current) return {};
        const aliases = res.conversation_id === key ? s.aliases : { ...s.aliases, [res.conversation_id]: key };
        const existing = s.items.find((i) => i.key === key);
        const item: ConversationItem = {
          key,
          id: res.conversation_id,
          // A saved chat keeps its (maybe renamed) title; a new one takes the server's.
          title: existing?.id ? existing.title : res.conversation_title,
          updatedAt: now,
        };
        // Newest activity first: the chat that just got an answer moves to the top.
        const items = [item, ...s.items.filter((i) => i.key !== key)];
        return {
          aliases,
          items,
          chats: {
            ...s.chats,
            [key]: {
              ...current,
              conversationId: res.conversation_id,
              title: current.conversationId ? (current.title ?? res.conversation_title) : res.conversation_title,
              status: "ready",
              messages: [...current.messages, toAssistantMessage(res)],
            },
          },
        };
      });
    } catch (err) {
      if (this.deleted.has(key)) return;
      // Stopped by the user: keep their message, show no error.
      if (!isAbortError(err)) {
        console.error("Chat request failed:", err);
        this.patchChat(key, { failedMessageId: userMessage.id, failedReason: failureReason(err) });
        // Maybe the server is down: find out now rather than at the next poll.
        void connection.check();
      }
    } finally {
      if (this.controllers.get(key) === controller) {
        this.controllers.delete(key);
        this.patchChat(key, { isSending: false });
      }
    }
  }

  // --- feedback ----------------------------------------------------------------

  private patchMessage(key: string, messageId: string, patch: Partial<Message>) {
    const chat = this.state.chats[key];
    if (!chat) return;
    this.patchChat(key, { messages: chat.messages.map((m) => (m.id === messageId ? { ...m, ...patch } : m)) });
  }

  /** Thumbs up/down (null clears). Optimistic; rolls back with a toast on failure. */
  setFeedback = (conversationId: string | undefined, messageId: string, feedback: Feedback) => {
    const key = conversationId ? this.keyFor(this.state, conversationId) : this.state.draftKey;
    const message = this.state.chats[key]?.messages.find((m) => m.id === messageId);
    if (!message || message.role !== "assistant") return;
    const previous = message.feedback ?? null;
    if (previous === feedback) return;

    this.patchMessage(key, messageId, { feedback });
    const run = () =>
      setMessageFeedback(messageId, feedback).catch((err: unknown) => {
        console.error("Saving feedback failed:", err);
        // Only undo if nothing newer was chosen meanwhile.
        const current = this.state.chats[key]?.messages.find((m) => m.id === messageId);
        if (current && (current.feedback ?? null) === feedback) this.patchMessage(key, messageId, { feedback: previous });
        toast.error("Couldn't save your feedback. Please try again.");
      });
    const next = (this.feedbackQueue.get(messageId) ?? Promise.resolve()).then(run);
    this.feedbackQueue.set(messageId, next);
    void next.finally(() => {
      if (this.feedbackQueue.get(messageId) === next) this.feedbackQueue.delete(messageId);
    });
  };

  // --- rename / delete -----------------------------------------------------------

  rename = (key: string, title: string) => {
    const next = title.trim().slice(0, 100);
    const item = this.state.items.find((i) => i.key === key);
    if (!item?.id || !next || next === item.title) return;
    const previous = item.title;
    const id = item.id;

    // Optimistic: show the new name now, put the old one back if the server says no.
    this.patchItem(key, { title: next });
    this.patchChat(key, { title: next });
    renameConversation(id, next).catch((err: unknown) => {
      console.error("Rename failed:", err);
      if (this.state.items.find((i) => i.key === key)?.title === next) {
        this.patchItem(key, { title: previous });
        this.patchChat(key, { title: previous });
      }
      toast.error("Couldn't rename the chat. Please try again.");
    });
  };

  remove = (key: string) => {
    const index = this.state.items.findIndex((i) => i.key === key);
    const item = this.state.items[index];
    if (!item?.id) return;
    const chat = this.state.chats[key];

    // Optimistic: remove now, restore in place if the server says no.
    this.deleted.add(key);
    this.set((s) => {
      const chats = { ...s.chats };
      delete chats[key];
      // The chat at "/" was this one (opened before its URL existed): start fresh.
      const draftKey = s.draftKey === key ? nextDraftKey() : s.draftKey;
      return { items: s.items.filter((i) => i.key !== key), chats, draftKey };
    });
    deleteConversation(item.id).catch((err: unknown) => {
      // Already gone is as good as deleted.
      if (err instanceof ApiError && err.status === 404) return;
      console.error("Delete failed:", err);
      this.deleted.delete(key);
      this.set((s) => {
        const items = [...s.items];
        items.splice(Math.min(index, items.length), 0, item);
        return { items, chats: chat ? { ...s.chats, [key]: chat } : s.chats };
      });
      toast.error("Couldn't delete the chat. Please try again.");
    });
  };
}
