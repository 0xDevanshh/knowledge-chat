"use client";

import { SidebarTrigger, useSidebar } from "@/components/ui/sidebar";
import { cn } from "@/lib/utils";

export function ChatHeader() {
  const { state } = useSidebar();

  return (
    <header className="sticky top-0 z-10 flex h-14 shrink-0 items-center gap-1 bg-background px-2">
      {/* Always shown on mobile; on desktop only when the sidebar is collapsed. */}
      <SidebarTrigger
        className={cn("size-9 text-muted-foreground hover:text-foreground", state === "expanded" && "md:hidden")}
      />
      <h1 className="flex items-baseline gap-1.5 px-1.5 text-lg font-medium">
        Knowledge Chat
        <span className="text-xs font-normal text-muted-foreground">beta</span>
      </h1>
    </header>
  );
}
