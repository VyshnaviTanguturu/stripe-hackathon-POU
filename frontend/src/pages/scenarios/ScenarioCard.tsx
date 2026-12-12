import { RotateCcw, ChevronDown, ChevronRight } from "lucide-react";
import { useState } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { StepRow } from "./StepRow";
import { useScenarioRunner } from "./useScenarioRunner";
import type { ScenarioDefinition } from "./scenarioDefinitions";
import type { ScenarioContext } from "./scenarioActions";

interface ScenarioCardProps {
  scenario: ScenarioDefinition;
  baseContext: ScenarioContext;
}

export function ScenarioCard({ scenario, baseContext }: ScenarioCardProps) {
  const { state, runStep, reset, allDone, hasFailed } = useScenarioRunner(
    scenario,
    baseContext,
  );
  const [expanded, setExpanded] = useState(true);

  const Icon = scenario.icon;
  const stepsCompleted = state.steps.filter(
    (s) => s.status === "success",
  ).length;

  return (
    <Card className={`border-t-2 ${scenario.accentColor}`}>
      <CardHeader
        className="cursor-pointer select-none"
        onClick={() => setExpanded(!expanded)}
      >
        <div className="flex items-center gap-3">
          <Icon className="w-5 h-5 text-t-secondary shrink-0" />
          <div className="flex-1 min-w-0">
            <CardTitle className="flex items-center gap-2">
              {scenario.title}
              <Badge variant={scenario.badge.variant}>
                {scenario.badge.label}
              </Badge>
              {allDone && (
                <Badge variant="success">Passed</Badge>
              )}
              {hasFailed && (
                <Badge variant="danger">Failed</Badge>
              )}
            </CardTitle>
            <p className="text-xs text-t-muted mt-0.5">
              {scenario.description}
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <span className="text-xs text-t-muted tabular-nums">
              {stepsCompleted}/{scenario.steps.length}
            </span>
            {expanded ? (
              <ChevronDown className="w-4 h-4 text-t-muted" />
            ) : (
              <ChevronRight className="w-4 h-4 text-t-muted" />
            )}
          </div>
        </div>
      </CardHeader>

      {expanded && (
        <CardContent>
          {/* Steps */}
          <div className="mt-1">
            {scenario.steps.map((stepDef, idx) => {
              const stepState = state.steps[idx];
              const isNextStep = idx === state.currentStepIndex;
              const dashLink =
                stepState.status === "success"
                  ? stepDef.dashboardLink?.(state.context) ?? null
                  : null;

              return (
                <StepRow
                  key={stepDef.id}
                  step={stepDef}
                  status={stepState.status}
                  result={stepState.result}
                  error={stepState.error}
                  isNextStep={isNextStep}
                  isLast={idx === scenario.steps.length - 1}
                  onRun={() => runStep(idx)}
                  dashboardLink={dashLink}
                />
              );
            })}
          </div>

          {/* Reset button */}
          {(allDone || hasFailed || stepsCompleted > 0) && (
            <div className="pt-3 border-t border-dark-border mt-2">
              <Button variant="ghost" size="sm" onClick={reset}>
                <RotateCcw className="w-3 h-3" />
                Reset scenario
              </Button>
            </div>
          )}
        </CardContent>
      )}
    </Card>
  );
}
