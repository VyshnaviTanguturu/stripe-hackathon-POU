import { forwardRef, type SelectHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

const Select = forwardRef<
  HTMLSelectElement,
  SelectHTMLAttributes<HTMLSelectElement>
>(({ className, children, ...props }, ref) => (
  <select
    ref={ref}
    className={cn(
      "flex h-9 w-full rounded-lg border border-dark-border bg-dark-surface px-3 py-2 text-sm text-t-primary focus:outline-none focus:ring-1 focus:ring-mint/50 focus:border-mint/50 disabled:cursor-not-allowed disabled:opacity-50 transition-colors appearance-none",
      className
    )}
    {...props}
  >
    {children}
  </select>
));
Select.displayName = "Select";

export { Select };
