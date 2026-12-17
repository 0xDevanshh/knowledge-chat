"use client";

import { useState, type KeyboardEvent } from "react";
import { useRouter } from "next/navigation";
import { MessageSquareIcon, SearchIcon } from "lucide-react";

import { useChatStoreState } from "@/components/conversations-provider";
import { useConversationActions } from "@/components/sidebar/chat-history";
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog";
import type { ConversationItem } from "@/lib/types";

interface SearchChatsDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function SearchChatsDialog({ open, onOpenChange }: SearchChatsDialogProps) {
  const { items } = useChatStoreState();
  const router = useRouter();
  const { select } = useConversationActions();
  const [query, setQuery] = useState("");

  const q = query.trim().toLowerCase();
  const results = q ? items.filter((i) => i.title.toLowerCase().includes(q)) : items;

  const pick = (item: ConversationItem) => {
    onOpenChange(false);
    select(item);
    if (item.id) router.push(`/c/${item.id}`);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.nativeEvent.isComposing && results[0]) {
      e.preventDefault();
      pick(results[0]);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        onOpenChange(next);
        if (!next) setQuery("");
      }}
    >
      <DialogContent className="top-[20%] translate-y-0 gap-0 p-0 sm:max-w-lg" showCloseButton={false}>
        <DialogTitle className="sr-only">Search chats</DialogTitle>
        <div className="flex items-center gap-2 border-b px-4">
          <SearchIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onKeyDown}
            placeholder="Search chats..."
            aria-label="Search chats"
            className="h-12 w-full bg-transparent text-sm outline-none placeholder:text-muted-foreground"
          />
        </div>
        <ul className="max-h-80 overflow-y-auto p-2" aria-label="Matching chats">
          {results.length === 0 ? (
            <li className="px-2 py-6 text-center text-sm text-muted-foreground">
              {items.length === 0 ? "No conversations yet" : "No chats found"}
            </li>
          ) : (
            results.map((item) => (
              <li key={item.key}>
                <button
                  type="button"
                  onClick={() => pick(item)}
                  className="flex w-full items-center gap-2.5 rounded-lg px-2 py-2 text-left text-sm hover:bg-accent focus-visible:bg-accent focus-visible:outline-none"
                >
                  <MessageSquareIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                  <span className="truncate">{item.title}</span>
                </button>
              </li>
            ))
          )}
        </ul>
      </DialogContent>
    </Dialog>
  );
}
