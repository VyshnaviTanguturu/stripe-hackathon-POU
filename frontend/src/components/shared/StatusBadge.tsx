import { Badge, type BadgeProps } from "@/components/ui/badge";
import { Tooltip, TooltipTrigger, TooltipContent } from "@/components/ui/tooltip";

type StatusVariant = "success" | "danger" | "warning" | "neutral" | "info";

const DEFAULT_MAP: Record<string, StatusVariant> = {
  // Reconcile
  success: "success",
  matched: "success",
  applied: "success",
  // Warnings
  warning: "warning",
  mismatch: "warning",
  pending_aggregation: "warning",
  not_run: "neutral",
  open: "warning",
  // Danger
  error: "danger",
  blocked: "danger",
  rejected: "danger",
  red: "danger",
  tampered: "danger",
  // Info
  amber: "warning",
  green: "success",
  info: "info",
  // Dispute
  needs_response: "warning",
  under_review: "info",
  won: "success",
  lost: "danger",
  // Receipt
  draft: "neutral",
  paid: "success",
  failed: "danger",
  // Forward
  sent: "success",
  negated: "danger",
};

const LABEL_MAP: Record<string, string> = {
  not_run: "Not run",
  pending_aggregation: "Pending",
  needs_response: "Needs response",
  under_review: "Under review",
};

interface StatusBadgeProps extends Omit<BadgeProps, "variant"> {
  status: string;
  colorMap?: Record<string, StatusVariant>;
  tooltip?: string;
}

export function StatusBadge({
  status,
  colorMap,
  tooltip,
  ...props
}: StatusBadgeProps) {
  const map = colorMap ?? DEFAULT_MAP;
  const variant = map[status] ?? "neutral";
  const label = LABEL_MAP[status] ?? status.replace(/_/g, " ");

  const badge = (
    <Badge variant={variant} className="capitalize" {...props}>
      {label}
    </Badge>
  );

  if (tooltip) {
    return (
      <Tooltip>
        <TooltipTrigger asChild>{badge}</TooltipTrigger>
        <TooltipContent>{tooltip}</TooltipContent>
      </Tooltip>
    );
  }

  return badge;
}
