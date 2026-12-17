"use client";

import { useEffect, useRef, type RefObject } from "react";

/** Within this many px of the bottom counts as "at the bottom". */
const NEAR_BOTTOM_PX = 120;

function prefersReducedMotion() {
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Keeps `containerRef` scrolled to the bottom when `trigger` changes, but only
 * if the user was already near the bottom, so reading older messages isn't
 * interrupted. `force` scrolls regardless (e.g. the user just sent a message).
 */
export function useAutoScroll(
  containerRef: RefObject<HTMLElement | null>,
  trigger: unknown,
  force: boolean,
) {
  const nearBottomRef = useRef(true);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const onScroll = () => {
      nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < NEAR_BOTTOM_PX;
    };
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => el.removeEventListener("scroll", onScroll);
  }, [containerRef]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || !(force || nearBottomRef.current)) return;
    el.scrollTo({ top: el.scrollHeight, behavior: prefersReducedMotion() ? "auto" : "smooth" });
    nearBottomRef.current = true;
  }, [containerRef, trigger, force]);
}
