"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { ArrowUpIcon, SquareIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";

interface ComposerProps {
  onSend: (text: string) => void;
  disabled?: boolean;
  /** A reply is being fetched: Enter won't send, and the button becomes Stop. */
  isLoading?: boolean;
  onStop?: () => void;
  /** The server is unreachable: typing still works, sending doesn't. */
  offline?: boolean;
  /** Focus on mount, and again whenever `focusKey` changes. Desktop only. */
  autoFocus?: boolean;
  focusKey?: unknown;
  className?: string;
}

/** A real mouse/trackpad: focusing on a touch device would pop up the keyboard. */
function isDesktop() {
  return window.matchMedia("(hover: hover) and (pointer: fine)").matches;
}

/** Don't steal focus from another field, a menu or a dialog. */
function focusIsBusy() {
  const active = document.activeElement;
  if (!active || active === document.body) return false;
  return active.closest('input, textarea, select, [contenteditable="true"], [role="dialog"], [role="alertdialog"], [role="menu"]') !== null;
}

/** Grow with the content; CSS `max-h` caps it at ~8 lines, after which it scrolls. */
function fitToContent(el: HTMLTextAreaElement) {
  el.style.height = "auto";
  el.style.height = `${el.scrollHeight}px`;
}

export function Composer({
  onSend,
  disabled = false,
  isLoading = false,
  onStop,
  offline = false,
  autoFocus = false,
  focusKey,
  className,
}: ComposerProps) {
  const [value, setValue] = useState("");
  // Unique per instance: Next keeps recently visited chats mounted (hidden),
  // so several composers can be in the DOM at once.
  const inputId = useId();
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const canSend = !disabled && !offline && !isLoading && value.trim() !== "";

  useEffect(() => {
    if (!autoFocus || !isDesktop() || focusIsBusy()) return;
    textareaRef.current?.focus({ preventScroll: true });
  }, [autoFocus, focusKey]);

  function send() {
    const text = value.trim();
    if (!canSend) return;
    onSend(text);
    setValue("");
    const el = textareaRef.current;
    if (el) {
      el.style.height = "auto";
      el.focus();
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    send();
  }

  function handleKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key !== "Enter" || e.shiftKey) return;
    // Enter that confirms an IME candidate (CJK input, etc.) must not send.
    // Safari reports keyCode 229 for it even after isComposing turns false.
    if (e.nativeEvent.isComposing || e.nativeEvent.keyCode === 229) return;
    e.preventDefault();
    send();
  }

  return (
    <div className={cn("mx-auto w-full max-w-3xl", className)}>
      <form
        onSubmit={handleSubmit}
        className="flex items-end gap-2 rounded-3xl border border-border bg-background py-2 pr-2 pl-4 dark:border-transparent dark:bg-secondary"
      >
        <label htmlFor={inputId} className="sr-only">
          Message
        </label>
        <textarea
          id={inputId}
          data-slot="composer-input"
          ref={textareaRef}
          rows={1}
          value={value}
          placeholder="Ask anything"
          onChange={(e) => {
            setValue(e.target.value);
            fitToContent(e.target);
          }}
          onKeyDown={handleKeyDown}
          className="max-h-[12.75rem] min-h-9 flex-1 resize-none overflow-y-auto bg-transparent py-1.5 text-base leading-6 outline-none placeholder:text-muted-foreground"
        />
        {isLoading ? (
          <Tooltip>
            <TooltipTrigger
              render={
                <Button
                  type="button"
                  size="icon"
                  aria-label="Stop generating"
                  onClick={onStop}
                  className="size-9 shrink-0 rounded-full"
                />
              }
            >
              <SquareIcon className="size-3.5 fill-current" />
            </TooltipTrigger>
            <TooltipContent side="top">Stop</TooltipContent>
          </Tooltip>
        ) : (
          <Tooltip>
            <TooltipTrigger
              render={
                <Button
                  type="submit"
                  size="icon"
                  aria-label={offline ? "Send message (unavailable: can't reach the server)" : "Send message"}
                  // Offline: aria-disabled (not disabled) so it can still be
                  // hovered/focused to show the tooltip explaining why.
                  disabled={!canSend && !offline}
                  aria-disabled={offline || undefined}
                  className="size-9 shrink-0 rounded-full disabled:bg-foreground/15 disabled:text-foreground/40 disabled:opacity-100 aria-disabled:cursor-not-allowed aria-disabled:bg-foreground/15 aria-disabled:text-foreground/40 aria-disabled:hover:bg-foreground/15"
                />
              }
            >
              <ArrowUpIcon className="size-5" />
            </TooltipTrigger>
            <TooltipContent side="top">{offline ? "Can't reach the server" : "Send message"}</TooltipContent>
          </Tooltip>
        )}
      </form>
      <p className="px-2 pt-2 text-center text-xs text-muted-foreground">
        Answers come from the knowledge base and may be incomplete.
      </p>
    </div>
  );
}
