"use client";

import { useCallback, useSyncExternalStore, type RefObject } from "react";

/** True when `ref` is scrolled more than `threshold` px above its bottom. */
export function useScrolledUp(ref: RefObject<HTMLElement | null>, threshold = 200): boolean {
  const subscribe = useCallback(
    (onChange: () => void) => {
      const el = ref.current;
      if (!el) return () => {};
      el.addEventListener("scroll", onChange, { passive: true });
      // Size changes (window, content) move the bottom without a scroll event.
      const ro = new ResizeObserver(onChange);
      ro.observe(el);
      for (const child of el.children) ro.observe(child);
      return () => {
        el.removeEventListener("scroll", onChange);
        ro.disconnect();
      };
    },
    [ref],
  );

  return useSyncExternalStore(
    subscribe,
    () => {
      const el = ref.current;
      return !!el && el.scrollHeight - el.scrollTop - el.clientHeight > threshold;
    },
    () => false,
  );
}
