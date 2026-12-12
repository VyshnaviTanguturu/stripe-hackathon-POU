import {
  Circle,
  Loader2,
  CheckCircle2,
  XCircle,
  ExternalLink,
  RotateCcw,
} from "lucide-react";
import { Link } from "react-router-dom";
import { Button } from "@/components/ui/button";
import { CountdownTimer } from "./CountdownTimer";
import type { StepDefinition } from "./scenarioDefinitions";
import type { StepStatus } from "./useScenarioRunner";

interface StepRowProps {
  step: StepDefinition;
  status: StepStatus;
  result: unknown | null;
  error: string | null;
  isNextStep: boolean;
  isLast: boolean;
  onRun: () => void;
  dashboardLink?: string | null;
}

const statusIcon: Record<StepStatus, React.ReactNode> = {
  pending: <Circle className="w-5 h-5 text-t-muted" />,
  running: <Loader2 className="w-5 h-5 text-mint animate-spin" />,
  success: <CheckCircle2 className="w-5 h-5 text-mint" />,
  failed: <XCircle className="w-5 h-5 text-danger" />,
};

export function StepRow({
  step,
  status,
  result,
  error,
  isNextStep,
  isLast,
  onRun,
  dashboardLink,
}: StepRowProps) {
  const showRunButton =
    isNextStep &&
    (status === "pending" || status === "failed") &&
    !step.autoExecute &&
    step.type !== "wait";

  const showRetryButton = status === "failed";

  return (
    <div className="relative flex gap-3">
      {/* Vertical line connector */}
      {!isLast && (
        <div className="absolute left-[9px] top-7 bottom-0 w-px bg-dark-border" />
      )}

      {/* Status icon */}
      <div className="relative z-10 shrink-0 mt-0.5">{statusIcon[status]}</div>

      {/* Content */}
      <div className="flex-1 pb-5 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span
            className={`text-sm font-medium ${
              status === "success"
                ? "text-t-primary"
                : status === "failed"
                  ? "text-danger"
                  : status === "running"
                    ? "text-t-primary"
                    : "text-t-secondary"
            }`}
          >
            {step.label}
          </span>

          {showRunButton && !showRetryButton && (
            <Button size="sm" variant="primary" onClick={onRun}>
              Run
            </Button>
          )}

          {showRetryButton && (
            <Button size="sm" variant="secondary" onClick={onRun}>
              <RotateCcw className="w-3 h-3" />
              Retry
            </Button>
          )}
        </div>

        {step.description && status !== "success" && (
          <p className="text-xs text-t-muted mt-0.5">{step.description}</p>
        )}

        {/* Countdown for wait steps */}
        {step.type === "wait" && status === "running" && (
          <CountdownTimer
            durationMs={step.waitMs ?? 3000}
            running={status === "running"}
          />
        )}

        {/* Error message */}
        {error && (
          <div className="mt-2 px-3 py-2 rounded-lg bg-danger/10 border border-danger/20">
            <p className="text-xs text-danger font-mono">{error}</p>
          </div>
        )}

        {/* Result block */}
        {result != null && status === "success" && step.type !== "wait" && (
          <pre className="mt-2 p-3 rounded-lg bg-dark-base border border-dark-border text-xs font-mono text-t-secondary overflow-x-auto max-h-32 overflow-y-auto">
            {JSON.stringify(result, null, 2)}
          </pre>
        )}

        {/* Dashboard link */}
        {dashboardLink && status === "success" && (
          <Link
            to={dashboardLink}
            className="inline-flex items-center gap-1.5 mt-2 text-xs text-mint hover:text-mint/80 font-medium transition-colors"
          >
            <ExternalLink className="w-3 h-3" />
            View in Dashboard
          </Link>
        )}
      </div>
    </div>
  );
}
