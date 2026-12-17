import type { CSSProperties } from "react";

import { AppSidebar } from "@/components/app-sidebar";
import { ChatHeader } from "@/components/chat/chat-header";
import { SidebarInset, SidebarProvider } from "@/components/ui/sidebar";

export default function Home() {
  return (
    <SidebarProvider
      className="h-dvh min-h-0 overflow-hidden"
      style={{ "--sidebar-width": "260px" } as CSSProperties}
    >
      <AppSidebar />
      {/* The inset is the scroll container, so the header can stick to its top. */}
      <SidebarInset className="h-dvh overflow-y-auto">
        <ChatHeader />
        <div className="flex flex-1 items-center justify-center px-4">
          <p className="text-muted-foreground">Chat coming soon.</p>
        </div>
      </SidebarInset>
    </SidebarProvider>
  );
}
