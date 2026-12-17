"use client";

import { AppleIcon, DropletIcon, DumbbellIcon, MoonIcon, type LucideIcon } from "lucide-react";

import { Composer } from "@/components/chat/composer";

const SUGGESTIONS: { text: string; Icon: LucideIcon }[] = [
  { text: "How much water should I drink daily?", Icon: DropletIcon },
  { text: "Build a beginner strength routine", Icon: DumbbellIcon },
  { text: "Tips for better sleep and recovery", Icon: MoonIcon },
  { text: "What should I eat before a workout?", Icon: AppleIcon },
];

interface EmptyStateProps {
  onSend: (text: string) => void;
  disabled?: boolean;
  /** The server is unreachable: suggestions and sending are off. */
  offline?: boolean;
}

export function EmptyState({ onSend, disabled = false, offline = false }: EmptyStateProps) {
  return (
    // motion-safe: the fade/slide only runs without prefers-reduced-motion.
    <div className="flex flex-1 flex-col items-center justify-center gap-6 px-4 pb-8 motion-safe:animate-in motion-safe:fade-in motion-safe:slide-in-from-bottom-2 motion-safe:duration-500">
      <h2 className="text-center text-3xl font-medium tracking-tight">What do you want to know?</h2>

      <Composer onSend={onSend} disabled={disabled} offline={offline} autoFocus />

      <ul className="grid w-full max-w-3xl grid-cols-1 gap-2 sm:grid-cols-2" aria-label="Suggested questions">
        {SUGGESTIONS.map(({ text, Icon }) => (
          <li key={text}>
            <button
              type="button"
              disabled={disabled || offline}
              onClick={() => onSend(text)}
              className="flex w-full items-center gap-3 rounded-2xl border border-border px-4 py-3 text-left text-sm transition-colors outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50"
            >
              <Icon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              <span>{text}</span>
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
