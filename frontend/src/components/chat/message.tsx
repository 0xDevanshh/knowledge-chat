import { EscalationCard } from "@/components/chat/escalation-card";
import { Followups } from "@/components/chat/followups";
import { Markdown } from "@/components/chat/markdown";
import { MessageMeta } from "@/components/chat/message-meta";
import type { Message as MessageType } from "@/lib/types";

export function UserMessage({ message }: { message: MessageType }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[70%] rounded-3xl bg-secondary px-5 py-2.5 break-words whitespace-pre-wrap">
        <span className="sr-only">You said: </span>
        {message.content}
      </div>
    </div>
  );
}

interface AssistantMessageProps {
  message: MessageType;
  /** Show follow-up suggestions (only the latest answer, when idle). */
  showFollowups: boolean;
  onFollowup: (question: string) => void;
}

// Order: answer → escalation card → meta row (label + sources) → follow-ups.
export function AssistantMessage({ message, showFollowups, onFollowup }: AssistantMessageProps) {
  return (
    <div className="flex flex-col gap-3">
      <div>
        <span className="sr-only">Knowledge Chat said: </span>
        <Markdown>{message.content}</Markdown>
      </div>
      {message.escalated && <EscalationCard email={message.supportEmail} phone={message.supportPhone} />}
      <MessageMeta message={message} />
      {showFollowups && <Followups questions={message.followups ?? []} onSelect={onFollowup} />}
    </div>
  );
}
