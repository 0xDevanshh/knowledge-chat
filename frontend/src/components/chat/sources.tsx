"use client";

import { ChevronDownIcon, FileTextIcon } from "lucide-react";

import { CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { SourceGroup } from "@/lib/source-name";

// Both parts must sit inside a <Collapsible> (see message-meta.tsx), so the
// toggle can share a row with the answer label while the list opens below it.

export function SourcesToggle({ count }: { count: number }) {
  return (
    <CollapsibleTrigger className="group/sources inline-flex h-6 items-center gap-1 rounded-md px-1.5 text-xs text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
      Sources ({count})
      <ChevronDownIcon
        aria-hidden
        className="size-3.5 transition-transform group-data-[panel-open]/sources:rotate-180 motion-reduce:transition-none"
      />
    </CollapsibleTrigger>
  );
}

export function SourcesList({ groups }: { groups: SourceGroup[] }) {
  return (
    <CollapsibleContent>
      <ul className="flex flex-wrap gap-1.5 pt-2" aria-label="Sources">
        {groups.map(({ name, originals }) => (
          <li key={name}>
            <Tooltip>
              <TooltipTrigger
                render={
                  // Focusable so the full source path is reachable by keyboard too.
                  <span
                    tabIndex={0}
                    className="inline-flex max-w-64 items-center gap-1.5 rounded-full bg-foreground/5 px-2.5 py-1 text-xs text-muted-foreground outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  />
                }
              >
                <FileTextIcon className="size-3.5 shrink-0" aria-hidden />
                <span className="truncate">{name}</span>
              </TooltipTrigger>
              <TooltipContent side="top">{originals.join(", ")}</TooltipContent>
            </Tooltip>
          </li>
        ))}
      </ul>
    </CollapsibleContent>
  );
}
