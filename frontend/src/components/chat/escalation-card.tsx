"use client";

import { CopyIcon, LifeBuoyIcon } from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

async function copy(text: string, what: string) {
  try {
    // Only available in secure contexts (https or localhost).
    await navigator.clipboard.writeText(text);
    toast.success(`${what} copied`);
  } catch {
    toast.error(`Couldn't copy the ${what.toLowerCase()}`);
  }
}

function ContactRow({ href, value, what }: { href: string; value: string; what: string }) {
  return (
    <div className="flex items-center gap-1">
      <span className="text-muted-foreground">{what}:</span>
      <a href={href} className="font-medium underline decoration-muted-foreground/50 underline-offset-2 hover:decoration-foreground">
        {value}
      </a>
      <Tooltip>
        <TooltipTrigger
          render={
            <Button
              variant="ghost"
              size="icon-xs"
              aria-label={`Copy ${what.toLowerCase()}`}
              onClick={() => void copy(value, what)}
              className="text-muted-foreground hover:text-foreground"
            />
          }
        >
          <CopyIcon />
        </TooltipTrigger>
        <TooltipContent side="top">Copy</TooltipContent>
      </Tooltip>
    </div>
  );
}

interface EscalationCardProps {
  email?: string | null;
  phone?: string | null;
}

export function EscalationCard({ email, phone }: EscalationCardProps) {
  return (
    <Alert className="rounded-2xl border-amber-500/20 bg-amber-500/5 px-4 py-3 dark:border-amber-400/15 dark:bg-amber-400/5">
      <LifeBuoyIcon className="text-amber-600 dark:text-amber-400/80" aria-hidden />
      <AlertTitle>Passed to our support team</AlertTitle>
      <AlertDescription className="space-y-2 text-muted-foreground">
        <p>I couldn&apos;t find a confident answer, so a support ticket was created.</p>
        {(email || phone) && (
          <div className="flex flex-col gap-1 text-sm text-foreground sm:flex-row sm:gap-5">
            {email && <ContactRow href={`mailto:${email}`} value={email} what="Email" />}
            {phone && <ContactRow href={`tel:${phone.replace(/[^\d+]/g, "")}`} value={phone} what="Phone" />}
          </div>
        )}
      </AlertDescription>
    </Alert>
  );
}
