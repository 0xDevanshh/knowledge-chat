import { RotateCcwIcon } from "lucide-react";

import { Message } from "@/components/chat/message";
import { Button } from "@/components/ui/button";
import type { Message as MessageType } from "@/lib/types";

interface MessageListProps {
  messages: MessageType[];
  isLoading: boolean;
  failedMessageId: string | null;
  onRetry: () => void;
}

function LoadingLine() {
  return (
    <p role="status" className="shimmer-text text-base leading-7">
      Searching knowledge base…
    </p>
  );
}

function ErrorLine({ onRetry }: { onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-destructive">
      <span>Something went wrong. Try again.</span>
      <Button variant="ghost" size="sm" onClick={onRetry} className="text-foreground">
        <RotateCcwIcon aria-hidden />
        Retry
      </Button>
    </div>
  );
}

export function MessageList({ messages, isLoading, failedMessageId, onRetry }: MessageListProps) {
  const last = messages.at(-1);
  const showError = !isLoading && failedMessageId !== null && last?.id === failedMessageId;

  return (
    <div role="log" aria-label="Conversation" className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 pt-4 pb-10">
      {messages.map((m) => (
        <Message key={m.id} message={m} />
      ))}
      {isLoading && <LoadingLine />}
      {showError && <ErrorLine onRetry={onRetry} />}
    </div>
  );
}
