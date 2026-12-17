import { Suspense } from "react";

import { ChatSkeleton } from "@/components/chat/chat-skeleton";
import { ChatFrame, ChatView } from "@/components/chat/chat-view";

/** A saved chat, loaded from the backend. */
export default function ConversationPage({ params }: PageProps<"/c/[id]">) {
  // With cacheComponents, the id isn't known at build time, so reading it
  // must sit inside Suspense (see Next.js docs: dynamic-routes).
  return (
    <Suspense
      fallback={
        <ChatFrame>
          <ChatSkeleton />
        </ChatFrame>
      }
    >
      {params.then(({ id }) => (
        <ChatView conversationId={id} />
      ))}
    </Suspense>
  );
}
