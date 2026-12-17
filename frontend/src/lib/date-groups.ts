import type { ConversationItem } from "@/lib/types";

export interface DateGroup {
  label: string;
  items: ConversationItem[];
}

const DAY_MS = 24 * 60 * 60 * 1000;

/**
 * Splits items (already newest first) into Today / Yesterday / Previous 7 days /
 * Previous 30 days / Older by local calendar day. Empty groups are left out.
 */
export function groupByDate(items: ConversationItem[], now: number): DateGroup[] {
  const startOfToday = new Date(now);
  startOfToday.setHours(0, 0, 0, 0);
  const today = startOfToday.getTime();

  const bounds: { label: string; from: number }[] = [
    { label: "Today", from: today },
    { label: "Yesterday", from: today - DAY_MS },
    { label: "Previous 7 days", from: today - 7 * DAY_MS },
    { label: "Previous 30 days", from: today - 30 * DAY_MS },
    { label: "Older", from: -Infinity },
  ];

  const groups: DateGroup[] = bounds.map(({ label }) => ({ label, items: [] }));
  for (const item of items) {
    const index = bounds.findIndex((b) => item.updatedAt >= b.from);
    groups[index].items.push(item);
  }
  return groups.filter((g) => g.items.length > 0);
}
