"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { isAbortError, sendChatMessage } from "@/lib/api";
import { toHistory } from "@/lib/chat-history";
import { createId } from "@/lib/id";
import type { ChatResponse, Message } from "@/lib/types";
import { getUserId } from "@/lib/user-id";

function toAssistantMessage(res: ChatResponse): Message {
  return {
    id: createId(),
    role: "assistant",
    content: res.answer,
    createdAt: Date.now(),
    answeredBy: res.answered_by,
    sources: res.sources,
    followups: res.followup_suggestions,
    escalated: res.escalated,
    supportEmail: res.support_email,
    supportPhone: res.support_phone,
    confidence: res.confidence,
    feedback: null,
  };
}

export interface UseChat {
  messages: Message[];
  isLoading: boolean;
  /** Id of the user message whose request failed (it has no reply yet). */
  failedMessageId: string | null;
  send: (text: string) => void;
  retry: () => void;
  stop: () => void;
}

export function useChat(): UseChat {
  const [messages, setMessages] = useState<Message[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [failedMessageId, setFailedMessageId] = useState<string | null>(null);

  // Mirrors of state for use inside async callbacks without stale closures.
  const messagesRef = useRef<Message[]>([]);
  const loadingRef = useRef(false);
  const controllerRef = useRef<AbortController | null>(null);

  const commitMessages = useCallback((next: Message[]) => {
    messagesRef.current = next;
    setMessages(next);
  }, []);

  /** Ask the backend to answer `userMessage`, using every message before it as history. */
  const request = useCallback(
    async (userMessage: Message) => {
      const index = messagesRef.current.findIndex((m) => m.id === userMessage.id);
      const history = toHistory(messagesRef.current.slice(0, index));

      const controller = new AbortController();
      controllerRef.current = controller;
      loadingRef.current = true;
      setIsLoading(true);
      setFailedMessageId(null);

      try {
        const res = await sendChatMessage(
          { user_id: getUserId(), message: userMessage.content, history },
          controller.signal,
        );
        commitMessages([...messagesRef.current, toAssistantMessage(res)]);
      } catch (err) {
        // Stopped by the user: keep their message, show no error.
        if (!isAbortError(err)) {
          console.error("Chat request failed:", err);
          setFailedMessageId(userMessage.id);
        }
      } finally {
        if (controllerRef.current === controller) {
          controllerRef.current = null;
          loadingRef.current = false;
          setIsLoading(false);
        }
      }
    },
    [commitMessages],
  );

  const send = useCallback(
    (text: string) => {
      const content = text.trim();
      if (!content || loadingRef.current) return;
      const userMessage: Message = { id: createId(), role: "user", content, createdAt: Date.now() };
      commitMessages([...messagesRef.current, userMessage]);
      void request(userMessage);
    },
    [commitMessages, request],
  );

  const retry = useCallback(() => {
    if (loadingRef.current || !failedMessageId) return;
    const message = messagesRef.current.find((m) => m.id === failedMessageId);
    if (message) void request(message);
  }, [failedMessageId, request]);

  const stop = useCallback(() => {
    controllerRef.current?.abort();
  }, []);

  // Don't leave a request running after the chat unmounts.
  useEffect(() => () => controllerRef.current?.abort(), []);

  return { messages, isLoading, failedMessageId, send, retry, stop };
}
