"use client";

import { useRef, type CSSProperties } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { ChatHeader } from "@/components/chat/chat-header";
import { Composer } from "@/components/chat/composer";
import { EmptyState } from "@/components/chat/empty-state";
import { MessageList } from "@/components/chat/message-list";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { useAutoScroll } from "@/hooks/use-auto-scroll";
import { useChat } from "@/hooks/use-chat";

export default function Home() {
  const { messages, isLoading, failedMessageId, send, retry, stop } = useChat();
  const scrollRef = useRef<HTMLElement>(null);

  // Follow new messages, the loading line and errors; always jump to the
  // bottom right after the user sends.
  useAutoScroll(scrollRef, `${messages.length}:${isLoading}:${failedMessageId}`, messages.at(-1)?.role === "user");

  return (
    <SidebarProvider
      className="h-dvh min-h-0 overflow-hidden"
      style={{ "--sidebar-width": "260px" } as CSSProperties}
    >
      <AppSidebar />
      {/* The inset is the scroll container, so the header and composer can stick to it. */}
      <SidebarInset ref={scrollRef} className="h-dvh overflow-y-auto">
        <ChatHeader />
        {messages.length === 0 ? (
          <EmptyState onSend={send} />
        ) : (
          <>
            <div className="flex-1">
              <MessageList messages={messages} isLoading={isLoading} failedMessageId={failedMessageId} onRetry={retry} onSend={send} />
            </div>
            <div className="sticky bottom-0 bg-background px-4 pb-3">
              <Composer onSend={send} isLoading={isLoading} onStop={stop} autoFocus />
            </div>
          </>
        )}
      </SidebarInset>
    </SidebarProvider>
  );
}
