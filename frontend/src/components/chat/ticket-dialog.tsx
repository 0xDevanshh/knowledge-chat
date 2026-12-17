"use client";

import { useId, useState, type FormEvent } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Textarea } from "@/components/ui/textarea";
import { ApiError, createSupportTicket } from "@/lib/api";

const COMMENT_MAX = 500;

interface TicketDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  question: string;
  answer: string;
  messageId: string;
}

/** Offered after a thumbs-down: raise a support ticket about this answer. */
export function TicketDialog({ open, onOpenChange, question, answer, messageId }: TicketDialogProps) {
  const [comment, setComment] = useState("");
  const [sending, setSending] = useState(false);
  const commentId = useId();

  const close = () => {
    onOpenChange(false);
    setComment("");
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (sending) return;
    setSending(true);
    try {
      const res = await createSupportTicket({
        query: question,
        draft_answer: answer,
        message_id: messageId,
        comment: comment.trim() || null,
      });
      close();
      toast.success("Support ticket created", {
        description: `Ticket ID: ${res.ticket_id}. Our team will follow up — or email ${res.support_email}.`,
        duration: 10_000,
      });
    } catch (err) {
      toast.error(err instanceof ApiError ? err.message : "Couldn't create the ticket. Please try again.");
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        // Don't drop a request in flight by closing underneath it.
        if (!next && sending) return;
        if (next) onOpenChange(true);
        else close();
      }}
    >
      <DialogContent className="sm:max-w-md">
        <form onSubmit={(e) => void submit(e)} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Sorry about that.</DialogTitle>
            <DialogDescription>Want us to raise a support ticket?</DialogDescription>
          </DialogHeader>
          <div className="grid gap-1.5">
            <label htmlFor={commentId} className="text-sm font-medium">
              What went wrong? <span className="font-normal text-muted-foreground">(optional)</span>
            </label>
            <Textarea
              id={commentId}
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              maxLength={COMMENT_MAX}
              rows={3}
              placeholder="e.g. The answer was out of date"
              className="max-h-40 resize-none"
              disabled={sending}
            />
          </div>
          <DialogFooter>
            <Button type="button" variant="outline" onClick={close} disabled={sending}>
              Not now
            </Button>
            <Button type="submit" disabled={sending}>
              {sending ? "Creating…" : "Create ticket"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
