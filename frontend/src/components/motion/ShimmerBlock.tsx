import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface ShimmerBlockProps {
  active?: boolean;
  className?: string;
  children: ReactNode;
}

export function ShimmerBlock({
  active = true,
  className,
  children,
}: ShimmerBlockProps) {
  return (
    <div className={cn("relative overflow-hidden", className)}>
      {children}
      {active && <div className="shimmer-overlay" />}
    </div>
  );
}
