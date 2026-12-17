"use client";

import { useState } from "react";

import { EscalationCard } from "@/components/chat/escalation-card";
import { Followups } from "@/components/chat/followups";
import { Markdown } from "@/components/chat/markdown";
import { MessageActions } from "@/components/chat/message-actions";
import { MessageMeta } from "@/components/chat/message-meta";
import { TicketDialog } from "@/components/chat/ticket-dialog";
import type { Feedback, Message as MessageType } from "@/lib/types";

export function UserMessage({ message }: { message: MessageType }) {
  return (
    <div className="flex justify-end">
      <div className="max-w-[70%] min-w-0 rounded-3xl bg-secondary px-5 py-2.5 whitespace-pre-wrap [overflow-wrap:anywhere]">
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
  /** The user message this answers (for support tickets). */
  question: string;
  /** Show the action bar at all (hidden while an answer is loading). */
  showActions: boolean;
  /** Keep the action bar visible without hover (the latest answer). */
  pinActions: boolean;
  onFeedback: (messageId: string, feedback: Feedback) => void;
}

// Order: answer → escalation card → meta row (label + sources) → actions → follow-ups.
export function AssistantMessage({
  message,
  showFollowups,
  onFollowup,
  question,
  showActions,
  pinActions,
  onFeedback,
}: AssistantMessageProps) {
  const [ticketOpen, setTicketOpen] = useState(false);

  const handleFeedback = (feedback: Feedback) => {
    onFeedback(message.id, feedback);
    if (feedback === "down") setTicketOpen(true);
  };

  return (
    <div className="group/message flex min-w-0 flex-col gap-3">
      <div>
        <span className="sr-only">Knowledge Chat said: </span>
        <Markdown>{message.content}</Markdown>
      </div>
      {message.escalated && <EscalationCard email={message.supportEmail} phone={message.supportPhone} />}
      <MessageMeta message={message} />
      {showActions && (
        <MessageActions
          content={message.content}
          feedback={message.feedback ?? null}
          onFeedback={handleFeedback}
          pinned={pinActions}
        />
      )}
      <TicketDialog
        open={ticketOpen}
        onOpenChange={setTicketOpen}
        question={question}
        answer={message.content}
        messageId={message.id}
      />
      {showFollowups && <Followups questions={message.followups ?? []} onSelect={onFollowup} />}
    </div>
  );
}
