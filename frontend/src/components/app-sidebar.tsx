"use client";

import { useCallback, useEffect } from "react";
import { BookOpenTextIcon, PanelLeftIcon, SearchIcon, SquarePenIcon } from "lucide-react";

import { ThemeMenu } from "@/components/theme-menu";
import { Button } from "@/components/ui/button";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

/** Cmd/Ctrl+Shift+O. Matched on `code` because Shift changes `key` to "O". */
function isNewChatShortcut(e: KeyboardEvent): boolean {
  return (e.metaKey || e.ctrlKey) && e.shiftKey && !e.altKey && e.code === "KeyO";
}

export function AppSidebar() {
  const { state, isMobile, setOpenMobile, toggleSidebar } = useSidebar();
  const collapsed = state === "collapsed" && !isMobile;

  const handleNewChat = useCallback(() => {
    // Real behaviour arrives with conversation state (step 7).
    console.log("New chat");
    if (isMobile) setOpenMobile(false);
  }, [isMobile, setOpenMobile]);

  // Registered here, outside the mobile Sheet's content, so it works whether
  // or not the drawer is open.
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.repeat || e.isComposing || !isNewChatShortcut(e)) return;
      e.preventDefault();
      handleNewChat();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [handleNewChat]);

  return (
    <Sidebar collapsible="icon" className="h-dvh group-data-[side=left]:border-r-0">
      <SidebarHeader className="h-14 flex-row items-center justify-between px-2 py-0">
        {collapsed ? (
          // Collapsed rail: the logo doubles as the expand button.
          <Tooltip>
            <TooltipTrigger
              render={
                <Button variant="ghost" size="icon" className="group/logo" aria-label="Open sidebar" onClick={toggleSidebar} />
              }
            >
              <BookOpenTextIcon className="group-hover/logo:hidden group-focus-visible/logo:hidden" />
              <PanelLeftIcon className="hidden group-hover/logo:block group-focus-visible/logo:block" />
            </TooltipTrigger>
            <TooltipContent side="right">Open sidebar</TooltipContent>
          </Tooltip>
        ) : (
          <>
            <div className="flex min-w-0 items-center gap-2 px-1.5">
              <BookOpenTextIcon className="size-5 shrink-0" aria-hidden />
              <span className="truncate text-[15px] font-semibold">Knowledge Chat</span>
            </div>
            <Tooltip>
              <TooltipTrigger
                render={
                  <Button
                    variant="ghost"
                    size="icon"
                    className="text-muted-foreground hover:text-foreground"
                    aria-label="Close sidebar"
                    onClick={toggleSidebar}
                  />
                }
              >
                <PanelLeftIcon />
              </TooltipTrigger>
              <TooltipContent side="bottom">Close sidebar</TooltipContent>
            </Tooltip>
          </>
        )}
      </SidebarHeader>

      <SidebarContent>
        <SidebarGroup className="py-1">
          <SidebarGroupContent>
            <SidebarMenu className="gap-0.5">
              <SidebarMenuItem>
                <SidebarMenuButton tooltip="New chat" aria-keyshortcuts="Control+Shift+O Meta+Shift+O" onClick={handleNewChat}>
                  <SquarePenIcon />
                  <span>New chat</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
              <SidebarMenuItem>
                {/* Non-functional placeholder until chat search exists. */}
                <SidebarMenuButton tooltip="Search chats">
                  <SearchIcon />
                  <span>Search chats</span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        <SidebarGroup className="group-data-[collapsible=icon]:hidden">
          <SidebarGroupLabel className="text-muted-foreground">Chats</SidebarGroupLabel>
          <SidebarGroupContent>
            <p className="px-2 py-1.5 text-sm text-muted-foreground">No conversations yet</p>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>

      <SidebarFooter>
        <SidebarMenu>
          <SidebarMenuItem>
            <ThemeMenu />
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarFooter>
    </Sidebar>
  );
}
