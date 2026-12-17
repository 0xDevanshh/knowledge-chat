"use client";

import { useState, type CSSProperties } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { ChatHeader } from "@/components/chat/chat-header";
import { Composer } from "@/components/chat/composer";
import { EmptyState } from "@/components/chat/empty-state";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";
import { createId } from "@/lib/id";
import type { Message } from "@/lib/types";

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);

  function handleSend(text: string) {
    const message: Message = { id: createId(), role: "user", content: text, createdAt: Date.now() };
    // Sending to the backend and rendering messages come in step 5.
    console.log("send", message);
    setMessages((prev) => [...prev, message]);
  }

  return (
    <SidebarProvider
      className="h-dvh min-h-0 overflow-hidden"
      style={{ "--sidebar-width": "260px" } as CSSProperties}
    >
      <AppSidebar />
      {/* The inset is the scroll container, so the header and composer can stick to it. */}
      <SidebarInset className="h-dvh overflow-y-auto">
        <ChatHeader />
        {messages.length === 0 ? (
          <EmptyState onSend={handleSend} />
        ) : (
          <>
            {/* Message list arrives in step 5. */}
            <div className="flex-1" />
            <div className="sticky bottom-0 bg-background px-4 pb-3">
              <Composer onSend={handleSend} autoFocus />
            </div>
          </>
        )}
      </SidebarInset>
    </SidebarProvider>
  );
}
