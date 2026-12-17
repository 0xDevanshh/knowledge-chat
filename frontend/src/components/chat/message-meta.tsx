"use client";

import { BookOpenIcon, CircleHelpIcon, ZapIcon, type LucideIcon } from "lucide-react";

import { SourcesList, SourcesToggle } from "@/components/chat/sources";
import { Collapsible } from "@/components/ui/collapsible";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { groupSources } from "@/lib/source-name";
import type { Message } from "@/lib/types";

/**
 * How each `answered_by` value is labelled. A new backend value only needs a
 * line here (and widening `AnsweredBy` in lib/types.ts). Unknown values
 * render no label. Cache hits keep their original source; see CachedLabel.
 */
const ANSWERED_BY: Record<string, { label: string; Icon: LucideIcon }> = {
  faq: { label: "FAQ", Icon: CircleHelpIcon },
  kb: { label: "Knowledge base", Icon: BookOpenIcon },
};

const pillClass =
  "inline-flex h-6 items-center gap-1 rounded-full bg-foreground/5 px-2 text-xs text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring";

function AnsweredByLabel({ answeredBy, confidence }: Pick<Message, "answeredBy" | "confidence">) {
  const config = answeredBy ? ANSWERED_BY[answeredBy] : undefined;
  if (!config) return null;
  const content = (
    <>
      <config.Icon className="size-3.5" aria-hidden />
      {config.label}
    </>
  );

  // Confidence lives in the tooltip only (FAQ answers have none).
  if (confidence == null) return <span className={pillClass}>{content}</span>;
  const percent = `Confidence: ${Math.round(confidence * 100)}%`;
  return (
    <Tooltip>
      <TooltipTrigger render={<span tabIndex={0} aria-label={`${config.label}. ${percent}`} className={pillClass} />}>
        {content}
      </TooltipTrigger>
      <TooltipContent side="top">{percent}</TooltipContent>
    </Tooltip>
  );
}

function CachedLabel({ similarity }: { similarity?: number | null }) {
  // Saved chats only know that an answer was cached, not how close the match was.
  const tip =
    similarity == null
      ? "Answered instantly from cache"
      : `Answered instantly from cache · ${Math.round(similarity * 100)}% match`;
  return (
    <Tooltip>
      <TooltipTrigger render={<span tabIndex={0} aria-label={`Cached. ${tip}`} className={pillClass} />}>
        <ZapIcon className="size-3.5" aria-hidden />
        Cached
      </TooltipTrigger>
      <TooltipContent side="top">{tip}</TooltipContent>
    </Tooltip>
  );
}

export function MessageMeta({ message }: { message: Message }) {
  const groups = groupSources(message.sources ?? []);
  const hasLabel = Boolean(message.answeredBy && ANSWERED_BY[message.answeredBy]);
  // Chitchat (and escalations with no sources) carry nothing to show.
  if (!hasLabel && !message.cached && groups.length === 0) return null;

  return (
    <Collapsible>
      <div className="flex flex-wrap items-center gap-2">
        <AnsweredByLabel answeredBy={message.answeredBy} confidence={message.confidence} />
        {message.cached && <CachedLabel similarity={message.cacheSimilarity} />}
        {groups.length > 0 && <SourcesToggle count={groups.length} />}
      </div>
      {groups.length > 0 && <SourcesList groups={groups} />}
    </Collapsible>
  );
}
