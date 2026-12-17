"use client";

import { usePathname, useRouter } from "next/navigation";

import { useChatStore, useChatStoreState } from "@/components/conversations-provider";
import { ConversationRow } from "@/components/sidebar/conversation-row";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  useSidebar,
} from "@/components/ui/sidebar";
import { useNow } from "@/hooks/use-now";
import { groupByDate } from "@/lib/date-groups";
import type { ConversationItem } from "@/lib/types";

// Fixed, varied widths: the shadcn menu skeleton picks random ones, which
// can't be prerendered.
const SKELETON_WIDTHS = ["78%", "62%", "85%", "55%", "70%"];

/** Five placeholder rows while the list loads (also the Suspense fallback). */
export function ChatHistorySkeleton() {
  return (
    <SidebarGroup className="group-data-[collapsible=icon]:hidden" aria-busy="true" aria-label="Loading chats">
      <SidebarGroupContent>
        <SidebarMenu>
          {SKELETON_WIDTHS.map((width) => (
            <li key={width} className="flex h-8 items-center px-2">
              <Skeleton className="h-4" style={{ width }} />
            </li>
          ))}
        </SidebarMenu>
      </SidebarGroupContent>
    </SidebarGroup>
  );
}

/** Whether `item` is the chat on screen. */
export function isActiveItem(item: ConversationItem, pathname: string, draftKey: string): boolean {
  if (item.id) return pathname === `/c/${item.id}`;
  return pathname === "/" && item.key === draftKey;
}

/** Shared by the history list and the search dialog: what picking / deleting a chat does. */
export function useConversationActions() {
  const store = useChatStore();
  const router = useRouter();
  const { isMobile, setOpenMobile } = useSidebar();

  const select = (item: ConversationItem) => {
    // A new chat still waiting for its first answer lives at "/".
    if (!item.id) {
      store.openDraft(item.key);
      router.push("/");
    }
    if (isMobile) setOpenMobile(false);
  };

  const remove = (item: ConversationItem) => {
    const { draftKey } = store.getSnapshot();
    const open = window.location.pathname === `/c/${item.id}` || (window.location.pathname === "/" && draftKey === item.key);
    store.remove(item.key);
    if (open) router.push("/");
  };

  const rename = (item: ConversationItem, title: string) => store.rename(item.key, title);

  return { select, remove, rename };
}

export function ChatHistory() {
  const store = useChatStore();
  const { listStatus, items, draftKey } = useChatStoreState();
  const pathname = usePathname();
  const now = useNow();
  const { select, remove, rename } = useConversationActions();

  if (listStatus === "loading" && items.length === 0) return <ChatHistorySkeleton />;

  if (listStatus === "error" && items.length === 0) {
    return (
      <SidebarGroup className="group-data-[collapsible=icon]:hidden">
        <SidebarGroupContent className="flex flex-col items-start gap-1 px-2 py-1.5 text-sm text-muted-foreground">
          Couldn&apos;t load your chats.
          <Button variant="link" size="sm" className="h-auto p-0" onClick={store.loadList}>
            Try again
          </Button>
        </SidebarGroupContent>
      </SidebarGroup>
    );
  }

  if (items.length === 0) {
    return (
      <SidebarGroup className="group-data-[collapsible=icon]:hidden">
        <SidebarGroupContent>
          <p className="px-2 py-1.5 text-sm text-muted-foreground">No conversations yet</p>
        </SidebarGroupContent>
      </SidebarGroup>
    );
  }

  // Before the clock is known (server render), everything counts as today.
  const groups = groupByDate(items, now || Number.MAX_SAFE_INTEGER);

  return (
    <>
      {groups.map((group) => (
        <SidebarGroup key={group.label} className="py-1 group-data-[collapsible=icon]:hidden">
          <SidebarGroupLabel className="text-muted-foreground">{group.label}</SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu className="gap-0.5">
              {group.items.map((item) => (
                <ConversationRow
                  key={item.key}
                  item={item}
                  active={isActiveItem(item, pathname, draftKey)}
                  onSelect={select}
                  onRename={rename}
                  onDelete={remove}
                />
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      ))}
    </>
  );
}
