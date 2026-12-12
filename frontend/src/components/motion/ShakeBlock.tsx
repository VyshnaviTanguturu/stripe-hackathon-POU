import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface ShakeBlockProps {
  active: boolean;
  className?: string;
  children: ReactNode;
}

export function ShakeBlock({ active, className, children }: ShakeBlockProps) {
  return (
    <div
      className={cn(
        "relative",
        active && "animate-shake border-danger",
        className
      )}
    >
      {children}
      {active && <div className="crack-line" />}
    </div>
  );
}
