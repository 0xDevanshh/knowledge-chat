import type { CSSProperties, ReactNode } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { ConversationsProvider } from "@/components/conversations-provider";
import { SidebarProvider } from "@/components/ui/sidebar";

/** Shared by "/" and "/c/[id]", so the sidebar and chat state survive switching chats. */
export default function ChatLayout({ children }: { children: ReactNode }) {
  return (
    <ConversationsProvider>
      <SidebarProvider className="h-dvh min-h-0 overflow-hidden" style={{ "--sidebar-width": "260px" } as CSSProperties}>
        <AppSidebar />
        {children}
      </SidebarProvider>
    </ConversationsProvider>
  );
}
