import { Card } from "@/components/ui/card";
import { CountUp } from "@/components/motion/CountUp";
import { cn } from "@/lib/cn";
import { TrendingUp, TrendingDown } from "lucide-react";

interface KpiCardProps {
  label: string;
  value: number;
  format?: (n: number) => string;
  delta?: number;
  deltaFormat?: (n: number) => string;
  variant?: "default" | "success" | "danger";
  className?: string;
}

export function KpiCard({
  label,
  value,
  format,
  delta,
  deltaFormat,
  variant = "default",
  className,
}: KpiCardProps) {
  const isPositive = delta !== undefined && delta >= 0;
  const valueColor =
    variant === "success"
      ? "text-mint"
      : variant === "danger"
        ? "text-danger"
        : "text-t-primary";

  return (
    <Card className={cn("px-5 py-4", className)}>
      <p className="text-xs font-medium text-t-muted uppercase tracking-wider mb-1">
        {label}
      </p>
      <div className="flex items-end gap-2">
        <CountUp
          value={value}
          format={format}
          className={cn("text-2xl font-semibold leading-none", valueColor)}
        />
        {delta !== undefined && (
          <span
            className={cn(
              "inline-flex items-center gap-0.5 text-xs font-medium px-1.5 py-0.5 rounded-full",
              isPositive
                ? "bg-mint/10 text-mint"
                : "bg-danger/10 text-danger"
            )}
          >
            {isPositive ? (
              <TrendingUp className="w-3 h-3" />
            ) : (
              <TrendingDown className="w-3 h-3" />
            )}
            {deltaFormat ? deltaFormat(Math.abs(delta)) : Math.abs(delta)}
          </span>
        )}
      </div>
    </Card>
  );
}
