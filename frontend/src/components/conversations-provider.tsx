"use client";

import { createContext, useContext, useEffect, useState, useSyncExternalStore, type ReactNode } from "react";

import { ChatStore, type StoreState } from "@/lib/chat-store";

const StoreContext = createContext<ChatStore | null>(null);

/** Chat history state for everything under it. Loads the list after mount. */
export function ConversationsProvider({ children }: { children: ReactNode }) {
  const [store] = useState(() => new ChatStore());

  useEffect(() => {
    store.loadList();
  }, [store]);

  return <StoreContext.Provider value={store}>{children}</StoreContext.Provider>;
}

export function useChatStore(): ChatStore {
  const store = useContext(StoreContext);
  if (!store) throw new Error("useChatStore must be used inside <ConversationsProvider>.");
  return store;
}

export function useChatStoreState(): StoreState {
  const store = useChatStore();
  return useSyncExternalStore(store.subscribe, store.getSnapshot, store.getSnapshot);
}
