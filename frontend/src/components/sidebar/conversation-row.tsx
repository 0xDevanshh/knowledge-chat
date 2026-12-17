"use client";

import { useRef, useState, type KeyboardEvent } from "react";
import Link from "next/link";
import { EllipsisIcon, PencilIcon, Trash2Icon } from "lucide-react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SidebarMenuAction, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar";
import type { ConversationItem } from "@/lib/types";

interface ConversationRowProps {
  item: ConversationItem;
  active: boolean;
  /** Called on picking the row (before navigation), e.g. to close the mobile drawer. */
  onSelect: (item: ConversationItem) => void;
  onRename: (item: ConversationItem, title: string) => void;
  onDelete: (item: ConversationItem) => void;
}

export function ConversationRow({ item, active, onSelect, onRename, onDelete }: ConversationRowProps) {
  const [renaming, setRenaming] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  // Set when a menu item opens something that takes focus (rename input,
  // delete dialog), so the menu doesn't pull focus back to its trigger.
  const keepFocusRef = useRef(false);
  const doneRef = useRef(false);

  const startRename = () => {
    keepFocusRef.current = true;
    doneRef.current = false;
    setRenaming(true);
  };

  const finishRename = (save: boolean, value: string) => {
    if (doneRef.current) return;
    doneRef.current = true;
    setRenaming(false);
    if (save) onRename(item, value);
  };

  const onKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.nativeEvent.isComposing) {
      e.preventDefault();
      finishRename(true, e.currentTarget.value);
    } else if (e.key === "Escape") {
      e.preventDefault();
      finishRename(false, "");
    }
  };

  if (renaming) {
    return (
      <SidebarMenuItem>
        <input
          aria-label="Chat title"
          defaultValue={item.title}
          maxLength={100}
          autoFocus
          onFocus={(e) => e.currentTarget.select()}
          onKeyDown={onKeyDown}
          onBlur={(e) => finishRename(true, e.currentTarget.value)}
          className="h-8 w-full rounded-md border border-sidebar-ring bg-sidebar px-2 text-sm text-sidebar-foreground outline-none"
        />
      </SidebarMenuItem>
    );
  }

  // A new chat still waiting for its first answer has no URL or server id yet.
  const pending = item.id === null;

  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        isActive={active}
        title={item.title}
        className="pr-8"
        render={pending ? <button type="button" /> : <Link href={`/c/${item.id}`} />}
        onClick={() => onSelect(item)}
      >
        <span className="truncate">{item.title}</span>
      </SidebarMenuButton>

      {!pending && (
        <>
          <DropdownMenu>
            <DropdownMenuTrigger
              render={<SidebarMenuAction showOnHover aria-label={`Options for ${item.title}`} className="top-1.5" />}
            >
              <EllipsisIcon />
            </DropdownMenuTrigger>
            <DropdownMenuContent
              side="bottom"
              align="start"
              className="w-40"
              finalFocus={() => {
                const keep = keepFocusRef.current;
                keepFocusRef.current = false;
                return !keep;
              }}
            >
              <DropdownMenuItem onClick={startRename}>
                <PencilIcon />
                Rename
              </DropdownMenuItem>
              <DropdownMenuItem
                variant="destructive"
                onClick={() => {
                  keepFocusRef.current = true;
                  setConfirmDelete(true);
                }}
              >
                <Trash2Icon />
                Delete
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>

          <AlertDialog open={confirmDelete} onOpenChange={setConfirmDelete}>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Delete chat?</AlertDialogTitle>
                <AlertDialogDescription>
                  This will delete <strong className="font-medium text-foreground">{item.title}</strong> and all its
                  messages. This can&apos;t be undone.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Cancel</AlertDialogCancel>
                <Button
                  className="bg-red-600 text-white hover:bg-red-700 focus-visible:ring-red-600/40"
                  onClick={() => {
                    setConfirmDelete(false);
                    onDelete(item);
                  }}
                >
                  Delete
                </Button>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </>
      )}
    </SidebarMenuItem>
  );
}
