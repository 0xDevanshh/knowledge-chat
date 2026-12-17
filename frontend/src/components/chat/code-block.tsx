"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { CheckIcon, CopyIcon } from "lucide-react";
import { toast } from "sonner";

const COPIED_MS = 2000;

interface CodeBlockProps {
  /** From the fence, e.g. "ts"; null if none. */
  language: string | null;
  /** Raw code, copied as-is. */
  code: string;
  className?: string;
  children: ReactNode;
}

/** Fenced code: a header (language + copy) above a horizontally scrolling box. */
export function CodeBlock({ language, code, className, children }: CodeBlockProps) {
  const [copied, setCopied] = useState(false);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => () => {
    if (timerRef.current) clearTimeout(timerRef.current);
  }, []);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
    } catch {
      toast.error("Couldn't copy the code");
      return;
    }
    setCopied(true);
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = setTimeout(() => setCopied(false), COPIED_MS);
  };

  return (
    <div className="my-4 overflow-hidden rounded-xl bg-code text-code-foreground" data-slot="code-block">
      <div className="flex items-center justify-between gap-2 border-b border-white/10 py-1 pr-1.5 pl-4 text-xs text-code-foreground/60">
        <span className="truncate font-mono">{language ?? "code"}</span>
        <button
          type="button"
          onClick={() => void copy()}
          aria-label={copied ? "Copied" : "Copy code"}
          className="flex h-7 items-center gap-1.5 rounded-md px-2 transition-colors outline-none hover:bg-white/10 hover:text-code-foreground focus-visible:ring-2 focus-visible:ring-ring"
        >
          {copied ? <CheckIcon className="size-3.5" aria-hidden /> : <CopyIcon className="size-3.5" aria-hidden />}
          <span aria-hidden>{copied ? "Copied" : "Copy"}</span>
        </button>
        <span aria-live="polite" className="sr-only">
          {copied ? "Copied" : ""}
        </span>
      </div>
      <pre className={className}>{children}</pre>
    </div>
  );
}
