"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { CheckIcon, CopyIcon, ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { Feedback } from "@/lib/types";
import { cn } from "@/lib/utils";

const COPIED_MS = 2000;

function ActionButton({
  label,
  onClick,
  pressed,
  children,
}: {
  label: string;
  onClick: () => void;
  pressed?: boolean;
  children: ReactNode;
}) {
  return (
    <Tooltip>
      <TooltipTrigger
        render={
          <Button
            variant="ghost"
            size="icon"
            aria-label={label}
            aria-pressed={pressed}
            onClick={onClick}
            className="text-muted-foreground hover:bg-accent hover:text-foreground"
          />
        }
      >
        {children}
      </TooltipTrigger>
      <TooltipContent side="bottom">{label}</TooltipContent>
    </Tooltip>
  );
}

interface MessageActionsProps {
  /** Raw markdown, copied as-is. */
  content: string;
  feedback: Feedback;
  onFeedback: (feedback: Feedback) => void;
  /** Always visible (latest answer). Otherwise shown on hover/focus on desktop; always on mobile. */
  pinned: boolean;
}

export function MessageActions({ content, feedback, onFeedback, pinned }: MessageActionsProps) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current);
  }, []);

  const copy = async () => {
    try {
      // Only available in secure contexts (https or localhost).
      await navigator.clipboard.writeText(content);
    } catch {
      toast.error("Couldn't copy the message");
      return;
    }
    setCopied(true);
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => setCopied(false), COPIED_MS);
  };

  // Clicking the selected thumb clears it.
  const toggle = (value: "up" | "down") => onFeedback(feedback === value ? null : value);

  return (
    <div
      role="toolbar"
      aria-label="Message actions"
      className={cn(
        "-ml-2 flex items-center gap-0.5 transition-opacity",
        !pinned && "md:opacity-0 md:group-hover/message:opacity-100 md:focus-within:opacity-100",
      )}
    >
      <ActionButton label={copied ? "Copied" : "Copy"} onClick={() => void copy()}>
        {copied ? <CheckIcon /> : <CopyIcon />}
      </ActionButton>
      {feedback !== "down" && (
        <ActionButton label={feedback === "up" ? "Remove good response" : "Good response"} pressed={feedback === "up"} onClick={() => toggle("up")}>
          <ThumbsUpIcon fill={feedback === "up" ? "currentColor" : "none"} />
        </ActionButton>
      )}
      {feedback !== "up" && (
        <ActionButton label={feedback === "down" ? "Remove bad response" : "Bad response"} pressed={feedback === "down"} onClick={() => toggle("down")}>
          <ThumbsDownIcon fill={feedback === "down" ? "currentColor" : "none"} />
        </ActionButton>
      )}
      <span aria-live="polite" className="sr-only">
        {copied ? "Copied" : ""}
      </span>
    </div>
  );
}
