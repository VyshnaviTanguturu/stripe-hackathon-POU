import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
} from "@/components/ui/tooltip";
import { cn } from "@/lib/cn";

interface WinStrengthMeterProps {
  strength: "strong" | "medium" | "weak";
  reason: string;
}

const config = {
  strong: { bars: 3, color: "bg-mint", label: "Strong", textColor: "text-mint" },
  medium: { bars: 2, color: "bg-warning", label: "Medium", textColor: "text-warning" },
  weak: { bars: 1, color: "bg-danger", label: "Weak", textColor: "text-danger" },
};

export function WinStrengthMeter({ strength, reason }: WinStrengthMeterProps) {
  const c = config[strength];

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <div className="flex items-center gap-2 cursor-default">
          <div className="flex items-end gap-0.5 h-5">
            {[1, 2, 3].map((level) => (
              <div
                key={level}
                className={cn(
                  "w-1.5 rounded-sm transition-colors",
                  level <= c.bars ? c.color : "bg-dark-border"
                )}
                style={{ height: `${level * 6 + 2}px` }}
              />
            ))}
          </div>
          <span className={cn("text-sm font-medium", c.textColor)}>
            {c.label}
          </span>
        </div>
      </TooltipTrigger>
      <TooltipContent>
        <span className="text-xs">{reason}</span>
      </TooltipContent>
    </Tooltip>
  );
}
