"use client";

import { useEffect, useLayoutEffect, useRef, type ReactNode } from "react";
import { usePathname, useRouter } from "next/navigation";
import { ArrowDownIcon, MessageSquareOffIcon, SquarePenIcon } from "lucide-react";
import { toast } from "sonner";

import { ChatHeader } from "@/components/chat/chat-header";
import { ChatSkeleton } from "@/components/chat/chat-skeleton";
import { Composer } from "@/components/chat/composer";
import { ConnectionBanner } from "@/components/chat/connection-banner";
import { EmptyState } from "@/components/chat/empty-state";
import { MessageList } from "@/components/chat/message-list";
import { useChatStore, useChatStoreState } from "@/components/conversations-provider";
import { Button } from "@/components/ui/button";
import { SidebarInset } from "@/components/ui/sidebar";
import { useAutoScroll } from "@/hooks/use-auto-scroll";
import { useConnection } from "@/hooks/use-connection";
import { useScrolledUp } from "@/hooks/use-scrolled-up";
import { cn } from "@/lib/utils";

const APP_TITLE = "Knowledge Chat";

/** The scrolling main column: sticky header on top, content below. */
export function ChatFrame({ children, scrollRef }: { children: ReactNode; scrollRef?: React.Ref<HTMLElement> }) {
  return (
    // The inset is the scroll container, so the header and composer can stick to it.
    <SidebarInset ref={scrollRef} className="h-dvh overflow-y-auto">
      <ChatHeader />
      <ConnectionBanner />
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
  const offline = useConnection().status === "offline";
  const scrolledUp = useScrolledUp(scrollRef);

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
  const failedReason = chat?.failedReason ?? null;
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

  const send = (text: string) => {
    // The composer blocks this already; follow-up suggestions land here too.
    if (offline) {
      toast.error("Can't reach the server. Try again when it's back.");
      return;
    }
    store.send(conversationId, text);
  };

  const scrollToBottom = () => {
    const el = scrollRef.current;
    if (!el) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    el.scrollTo({ top: el.scrollHeight, behavior: reduce ? "auto" : "smooth" });
  };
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
    body = <EmptyState onSend={send} offline={offline} />;
  } else {
    body = (
      <>
        <div className="flex-1">
          <MessageList
            messages={messages}
            isLoading={isSending}
            failedMessageId={failedMessageId}
            failedReason={failedReason}
            onRetry={() => store.retry(conversationId)}
            onSend={send}
            onFeedback={(messageId, feedback) => store.setFeedback(conversationId, messageId, feedback)}
          />
        </div>
        {/* Bottom padding clears the home indicator on notched phones. */}
        <div className="sticky bottom-0 bg-background px-4 pb-[max(0.75rem,env(safe-area-inset-bottom))]">
          <button
            type="button"
            onClick={scrollToBottom}
            aria-label="Scroll to bottom"
            aria-hidden={!scrolledUp}
            inert={!scrolledUp}
            data-state={scrolledUp ? "visible" : "hidden"}
            className={cn(
              "absolute bottom-full left-1/2 mb-3 flex size-9 -translate-x-1/2 items-center justify-center rounded-full border border-border bg-background text-foreground shadow-md transition-[opacity,translate] duration-200 outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring motion-reduce:transition-none",
              scrolledUp ? "translate-y-0 opacity-100" : "pointer-events-none translate-y-1 opacity-0",
            )}
          >
            <ArrowDownIcon className="size-4" aria-hidden />
          </button>
          {/* key: a fresh composer (empty) for each chat. Refocused when an answer arrives (desktop). */}
          <Composer
            key={key}
            onSend={send}
            isLoading={isSending}
            offline={offline}
            onStop={() => store.stop(conversationId)}
            autoFocus
            focusKey={isSending ? null : messages.length}
          />
        </div>
      </>
    );
  }

  return <ChatFrame scrollRef={scrollRef}>{body}</ChatFrame>;
}
