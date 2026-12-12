import type { Transition } from "framer-motion";

export const transitions = {
  fast: { duration: 0.15, ease: "easeOut" } satisfies Transition,
  default: { duration: 0.2, ease: "easeOut" } satisfies Transition,
  spring: { type: "spring", stiffness: 300, damping: 24 } satisfies Transition,
  slow: { duration: 0.4, ease: "easeInOut" } satisfies Transition,
};

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined") return false;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
