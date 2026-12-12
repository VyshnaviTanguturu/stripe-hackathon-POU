import { ShieldCheck, ShieldAlert, ShieldOff, Lock } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/cn";
import { shortHash } from "@/lib/format";

interface GuardrailSentenceProps {
  text: string;
  status: string; // "green" | "amber" | "red"
  reasons?: string[];
  citations?: { seal_ids?: string[]; stripe_refs?: string[] };
  included?: boolean;
  className?: string;
  onSealClick?: (sealId: string) => void;
}

const statusConfig = {
  green: {
    icon: ShieldCheck,
    border: "border-l-mint",
    iconColor: "text-mint",
  },
  amber: {
    icon: ShieldAlert,
    border: "border-l-warning",
    iconColor: "text-warning",
  },
  red: {
    icon: ShieldOff,
    border: "border-l-danger",
    iconColor: "text-danger",
  },
};

export function GuardrailSentence({
  text,
  status,
  reasons,
  citations,
  included = true,
  className,
  onSealClick,
}: GuardrailSentenceProps) {
  const config = statusConfig[status as keyof typeof statusConfig] ?? statusConfig.green;
  const Icon = config.icon;

  return (
    <div
      className={cn(
        "border-l-2 pl-3 py-2 rounded-r-lg bg-dark-surface/50",
        config.border,
        !included && "opacity-50",
        className
      )}
    >
      <div className="flex items-start gap-2">
        <Icon className={cn("w-4 h-4 mt-0.5 shrink-0", config.iconColor)} />
        <div className="flex-1 min-w-0">
          <p
            className={cn(
              "text-sm text-t-primary",
              !included && "line-through"
            )}
          >
            {text}
          </p>
          {/* Citation chips */}
          {citations && (
            <div className="flex flex-wrap gap-1 mt-1.5">
              {citations.seal_ids?.map((id) => (
                <button
                  key={id}
                  onClick={() => onSealClick?.(id)}
                  className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-mint/10 text-mint text-[10px] font-mono hover:bg-mint/20 transition-colors cursor-pointer"
                >
                  <Lock className="w-2.5 h-2.5" />
                  {shortHash(id)}
                </button>
              ))}
              {citations.stripe_refs?.map((ref) => (
                <Badge key={ref} variant="info" className="text-[10px] px-1.5 py-0">
                  {ref}
                </Badge>
              ))}
            </div>
          )}
          {/* Guardrail reasons */}
          {reasons && reasons.length > 0 && (
            <div className="flex flex-wrap gap-1 mt-1.5">
              {reasons.map((r) => (
                <Badge
                  key={r}
                  variant={status === "red" ? "danger" : "warning"}
                  className="text-[10px] px-1.5 py-0"
                >
                  {r}
                </Badge>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
