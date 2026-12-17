import { Markdown } from "@/components/chat/markdown";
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

export function AssistantMessage({ message }: { message: MessageType }) {
  return (
    <div>
      <span className="sr-only">Knowledge Chat said: </span>
      <Markdown>{message.content}</Markdown>
    </div>
  );
}

export function Message({ message }: { message: MessageType }) {
  return message.role === "user" ? <UserMessage message={message} /> : <AssistantMessage message={message} />;
}
