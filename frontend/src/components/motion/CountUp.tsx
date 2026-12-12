import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/cn";
import { prefersReducedMotion } from "@/lib/motion";

interface CountUpProps {
  value: number;
  duration?: number;
  format?: (n: number) => string;
  className?: string;
}

export function CountUp({
  value,
  duration = 500,
  format = (n) => n.toLocaleString("en-US"),
  className,
}: CountUpProps) {
  const [display, setDisplay] = useState(value);
  const prevRef = useRef(value);
  const [flash, setFlash] = useState<"up" | "down" | null>(null);

  useEffect(() => {
    const prev = prevRef.current;
    prevRef.current = value;

    if (prev === value) return;
    if (prefersReducedMotion()) {
      setDisplay(value);
      return;
    }

    setFlash(value > prev ? "up" : "down");
    const timeout = setTimeout(() => setFlash(null), 600);

    const start = performance.now();
    const animate = (now: number) => {
      const elapsed = now - start;
      const progress = Math.min(elapsed / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3); // easeOutCubic
      setDisplay(prev + (value - prev) * eased);
      if (progress < 1) requestAnimationFrame(animate);
    };
    requestAnimationFrame(animate);

    return () => clearTimeout(timeout);
  }, [value, duration]);

  return (
    <span
      className={cn(
        "tabular-nums transition-colors duration-300",
        flash === "up" && "text-mint",
        flash === "down" && "text-danger",
        className
      )}
    >
      {format(display)}
    </span>
  );
}
