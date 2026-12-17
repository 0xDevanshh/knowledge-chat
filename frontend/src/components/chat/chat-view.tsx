"use client";

import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { MessageSquareOffIcon, SquarePenIcon } from "lucide-react";

import { ChatHeader } from "@/components/chat/chat-header";
import { ChatSkeleton } from "@/components/chat/chat-skeleton";
import { Composer } from "@/components/chat/composer";
import { EmptyState } from "@/components/chat/empty-state";
import { MessageList } from "@/components/chat/message-list";
import { useChatStore, useChatStoreState } from "@/components/conversations-provider";
import { Button } from "@/components/ui/button";
import { SidebarInset } from "@/components/ui/sidebar";
import { useAutoScroll } from "@/hooks/use-auto-scroll";

const APP_TITLE = "Knowledge Chat";

/** The scrolling main column: sticky header on top, content below. */
export function ChatFrame({ children, scrollRef }: { children: ReactNode; scrollRef?: React.Ref<HTMLElement> }) {
  return (
    // The inset is the scroll container, so the header and composer can stick to it.
    <SidebarInset ref={scrollRef} className="h-dvh overflow-y-auto">
      <ChatHeader />
      {children}
    </SidebarInset>
  );
}

function CenteredNotice({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="flex flex-1 flex-col items-center justify-center gap-4 px-4 pb-16 text-center">
      <MessageSquareOffIcon className="size-8 text-muted-foreground" aria-hidden />
      <h2 className="text-xl font-medium">{title}</h2>
      {children}
    </div>
  );
}

/**
 * One chat. Without `conversationId` it's the new chat at "/": once its first
 * answer arrives the URL becomes /c/[id] in place (no navigation, no remount).
 */
export function ChatView({ conversationId: routeParam }: { conversationId?: string }) {
  const store = useChatStore();
  const state = useChatStoreState();
  const router = useRouter();
  const pathname = usePathname();
  const scrollRef = useRef<HTMLElement>(null);

  // The "/" page can be showing a /c/[id] URL: after a new chat's URL was
  // swapped in place, or when Back returns to such a history entry (which
  // restores the "/" page). The URL decides which chat is shown.
  const conversationId = routeParam ?? /^\/c\/([^/]+)$/.exec(pathname)?.[1];

  const key = conversationId ? store.keyFor(state, conversationId) : state.draftKey;
  const chat = state.chats[key];
  const item = state.items.find((i) => i.key === key);
  const messages = chat?.messages ?? [];
  const isSending = chat?.isSending ?? false;
  const failedMessageId = chat?.failedMessageId ?? null;
  // Before the chat entry exists (first render of /c/[id]), treat it as loading.
  const status = chat?.status ?? (conversationId ? "loading" : "ready");
  const title = chat?.title ?? item?.title ?? null;

  useEffect(() => {
    if (conversationId) store.ensureChat(conversationId);
  }, [conversationId, store]);

  // New chat got its id: give it a real URL without leaving the page.
  const newId = conversationId ? null : (chat?.conversationId ?? null);
  useEffect(() => {
    if (newId && window.location.pathname === "/") window.history.replaceState(null, "", `/c/${newId}`);
  }, [newId]);

  useEffect(() => {
    document.title = title ?? APP_TITLE;
  }, [title]);

  // Opening a chat starts at its latest message, without animating.
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (el && status === "ready") el.scrollTop = el.scrollHeight;
  }, [key, status]);

  // Follow new messages, the loading line and errors; always jump to the
  // bottom right after the user sends.
  useAutoScroll(scrollRef, `${key}:${messages.length}:${isSending}:${failedMessageId}`, messages.at(-1)?.role === "user");

  const send = (text: string) => store.send(conversationId, text);
  const startNewChat = () => {
    store.newChat();
    router.push("/");
  };

  let body: ReactNode;
  if (status === "loading") {
    body = <ChatSkeleton />;
  } else if (status === "not-found") {
    body = (
      <CenteredNotice title="Conversation not found">
        <p className="text-sm text-muted-foreground">It may have been deleted, or the link is wrong.</p>
        <Button onClick={startNewChat}>
          <SquarePenIcon />
          New chat
        </Button>
      </CenteredNotice>
    );
  } else if (status === "error") {
    body = (
      <CenteredNotice title="Couldn't load this conversation">
        <p className="text-sm text-muted-foreground">Check your connection and try again.</p>
        <Button variant="outline" onClick={() => conversationId && store.ensureChat(conversationId)}>
          Try again
        </Button>
      </CenteredNotice>
    );
  } else if (messages.length === 0) {
    body = <EmptyState onSend={send} />;
  } else {
    body = (
      <>
        <div className="flex-1">
          <MessageList
            messages={messages}
            isLoading={isSending}
            failedMessageId={failedMessageId}
            onRetry={() => store.retry(conversationId)}
            onSend={send}
            onFeedback={(messageId, feedback) => store.setFeedback(conversationId, messageId, feedback)}
          />
        </div>
        <div className="sticky bottom-0 bg-background px-4 pb-3">
          {/* key: a fresh composer (empty, focused) for each chat. */}
          <Composer key={key} onSend={send} isLoading={isSending} onStop={() => store.stop(conversationId)} autoFocus />
        </div>
      </>
    );
  }

  return <ChatFrame scrollRef={scrollRef}>{body}</ChatFrame>;
}
