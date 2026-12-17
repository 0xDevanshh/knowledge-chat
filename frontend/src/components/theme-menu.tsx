"use client";

import { MonitorIcon, MoonIcon, SunIcon } from "lucide-react";
import { useTheme } from "next-themes";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SidebarMenuButton } from "@/components/ui/sidebar";
import { Skeleton } from "@/components/ui/skeleton";
import { useMounted } from "@/hooks/use-mounted";

const THEMES = [
  { value: "light", label: "Light", Icon: SunIcon },
  { value: "dark", label: "Dark", Icon: MoonIcon },
  { value: "system", label: "System", Icon: MonitorIcon },
] as const;

export function ThemeMenu() {
  const { theme, setTheme } = useTheme();
  const mounted = useMounted();

  // The stored theme is unknown on the server; a placeholder avoids
  // rendering the wrong icon/label and then swapping it after hydration.
  if (!mounted) {
    return (
      <div className="flex h-8 items-center gap-2 p-2" aria-hidden>
        <Skeleton className="size-4 shrink-0 rounded-full" />
        <Skeleton className="h-3 w-16 group-data-[collapsible=icon]:hidden" />
      </div>
    );
  }

  const current = THEMES.find((t) => t.value === theme) ?? THEMES[1];

  return (
    <DropdownMenu>
      <SidebarMenuButton tooltip={`Theme: ${current.label}`} render={<DropdownMenuTrigger />}>
        <current.Icon />
        <span>{current.label} theme</span>
      </SidebarMenuButton>
      <DropdownMenuContent side="top" align="start" className="min-w-40">
        <DropdownMenuGroup>
          <DropdownMenuLabel>Theme</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={current.value} onValueChange={(value: string) => setTheme(value)}>
            {THEMES.map(({ value, label, Icon }) => (
              <DropdownMenuRadioItem key={value} value={value}>
                <Icon />
                {label}
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
        </DropdownMenuGroup>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
