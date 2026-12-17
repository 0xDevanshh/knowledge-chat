"use client";

import { WifiOffIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useConnection } from "@/hooks/use-connection";
import { connection } from "@/lib/connection";
import { cn } from "@/lib/utils";

/** Slim notice under the header while the backend can't be reached. */
export function ConnectionBanner() {
  const { status, checking } = useConnection();
  const offline = status === "offline";

  return (
    <>
      {/* Always mounted so screen readers hear the change. */}
      <p role="status" className="sr-only">
        {offline ? "Can't reach the server. Retrying." : ""}
      </p>
      {/* Height animates 0fr → 1fr; reduced motion just shows/hides. */}
      <div
        aria-hidden={!offline}
        inert={!offline}
        data-state={offline ? "open" : "closed"}
        className={cn(
          "sticky top-14 z-10 grid bg-background transition-[grid-template-rows] duration-300 ease-out motion-reduce:transition-none",
          offline ? "grid-rows-[1fr]" : "grid-rows-[0fr]",
        )}
      >
        <div className="overflow-hidden">
          <div
            className={cn(
              "mx-auto mb-2 flex w-[calc(100%-2rem)] max-w-3xl items-center gap-2 rounded-lg border border-amber-500/25 bg-amber-500/10 py-1 pr-1 pl-3 text-sm text-amber-900 transition-[translate,opacity] duration-300 ease-out motion-reduce:transition-none dark:text-amber-200/90",
              offline ? "translate-y-0 opacity-100" : "-translate-y-2 opacity-0",
            )}
          >
            <WifiOffIcon className="size-4 shrink-0" aria-hidden />
            <span className="min-w-0 flex-1">Can&apos;t reach the server. Retrying…</span>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => void connection.check()}
              disabled={checking}
              className="shrink-0 text-current hover:bg-amber-500/15"
            >
              Retry now
            </Button>
          </div>
        </div>
      </div>
    </>
  );
}
