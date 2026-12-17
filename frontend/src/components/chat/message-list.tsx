import { RotateCcwIcon } from "lucide-react";

import { AssistantMessage, UserMessage } from "@/components/chat/message";
import { Button } from "@/components/ui/button";
import type { Feedback, Message as MessageType } from "@/lib/types";

interface MessageListProps {
  messages: MessageType[];
  isLoading: boolean;
  failedMessageId: string | null;
  /** Specific text for the error line; the generic message when null. */
  failedReason?: string | null;
  onRetry: () => void;
  /** Sends a follow-up suggestion as a new user message. */
  onSend: (text: string) => void;
  onFeedback: (messageId: string, feedback: Feedback) => void;
}

function LoadingLine() {
  return (
    <p role="status" className="shimmer-text text-base leading-7">
      Searching knowledge base…
    </p>
  );
}

function ErrorLine({ reason, onRetry }: { reason?: string | null; onRetry: () => void }) {
  return (
    <div role="alert" className="flex flex-wrap items-center gap-x-3 gap-y-1 text-destructive">
      <span>{reason ?? "Something went wrong. Try again."}</span>
      <Button variant="ghost" size="sm" onClick={onRetry} className="text-foreground">
        <RotateCcwIcon aria-hidden />
        Retry
      </Button>
    </div>
  );
}

export function MessageList({ messages, isLoading, failedMessageId, failedReason, onRetry, onSend, onFeedback }: MessageListProps) {
  const last = messages.at(-1);
  // Question each answer replies to: the closest user message before it.
  const questions = new Map<string, string>();
  messages.reduce((q, m) => {
    if (m.role === "user") return m.content;
    questions.set(m.id, q);
    return q;
  }, "");
  const showError = !isLoading && failedMessageId !== null && last?.id === failedMessageId;

  return (
    <div role="log" aria-label="Conversation" className="mx-auto flex w-full max-w-3xl flex-col gap-8 px-4 pt-4 pb-10">
      {messages.map((m) => {
        if (m.role === "user") return <UserMessage key={m.id} message={m} />;
        const latest = !isLoading && m.id === last?.id;
        return (
          <AssistantMessage
            key={m.id}
            message={m}
            showFollowups={latest}
            onFollowup={onSend}
            question={questions.get(m.id) ?? ""}
            showActions={!isLoading}
            pinActions={latest}
            onFeedback={onFeedback}
          />
        );
      })}
      {isLoading && <LoadingLine />}
      {showError && <ErrorLine reason={failedReason} onRetry={onRetry} />}
    </div>
  );
}
