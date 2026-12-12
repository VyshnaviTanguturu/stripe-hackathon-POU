import { useReducer, useCallback, useEffect, useRef } from "react";
import type { ScenarioDefinition } from "./scenarioDefinitions";
import type { ScenarioContext } from "./scenarioActions";

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

export type StepStatus = "pending" | "running" | "success" | "failed";

export interface StepState {
  status: StepStatus;
  result: unknown | null;
  error: string | null;
}

export interface RunnerState {
  steps: StepState[];
  currentStepIndex: number;
  isRunning: boolean;
  context: ScenarioContext;
}

/* ------------------------------------------------------------------ */
/*  Reducer                                                            */
/* ------------------------------------------------------------------ */

type Action =
  | { type: "RESET"; context: ScenarioContext; stepCount: number }
  | { type: "START_STEP"; index: number }
  | {
      type: "STEP_SUCCESS";
      index: number;
      result: unknown;
      contextPatch?: Record<string, unknown>;
    }
  | { type: "STEP_FAILED"; index: number; error: string };

function reducer(state: RunnerState, action: Action): RunnerState {
  switch (action.type) {
    case "RESET":
      return {
        steps: Array.from({ length: action.stepCount }, () => ({
          status: "pending" as const,
          result: null,
          error: null,
        })),
        currentStepIndex: 0,
        isRunning: false,
        context: action.context,
      };

    case "START_STEP":
      return {
        ...state,
        isRunning: true,
        steps: state.steps.map((s, i) =>
          i === action.index ? { ...s, status: "running" } : s,
        ),
      };

    case "STEP_SUCCESS":
      return {
        ...state,
        isRunning: false,
        currentStepIndex: action.index + 1,
        steps: state.steps.map((s, i) =>
          i === action.index
            ? { status: "success", result: action.result, error: null }
            : s,
        ),
        context: action.contextPatch
          ? { ...state.context, ...action.contextPatch }
          : state.context,
      };

    case "STEP_FAILED":
      return {
        ...state,
        isRunning: false,
        steps: state.steps.map((s, i) =>
          i === action.index
            ? { ...s, status: "failed", error: action.error }
            : s,
        ),
      };

    default:
      return state;
  }
}

/* ------------------------------------------------------------------ */
/*  Hook                                                               */
/* ------------------------------------------------------------------ */

export function useScenarioRunner(
  scenario: ScenarioDefinition,
  baseContext: ScenarioContext,
) {
  const [state, dispatch] = useReducer(reducer, {
    steps: scenario.steps.map(() => ({
      status: "pending" as const,
      result: null,
      error: null,
    })),
    currentStepIndex: 0,
    isRunning: false,
    context: baseContext,
  });

  // Track whether we're mounted to avoid state updates after unmount
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  // Ref to always have latest context in async callbacks
  const contextRef = useRef(state.context);
  contextRef.current = state.context;

  const runStep = useCallback(
    async (index: number) => {
      dispatch({ type: "START_STEP", index });
      const stepDef = scenario.steps[index];

      try {
        const result = await stepDef.action(contextRef.current);

        if (!mountedRef.current) return;

        // Run assertion if present
        if (stepDef.assert) {
          const assertResult = stepDef.assert(result, contextRef.current);
          if (!assertResult.passed) {
            dispatch({
              type: "STEP_FAILED",
              index,
              error: assertResult.message,
            });
            return;
          }
        }

        const contextPatch = stepDef.extractContext?.(
          result,
          contextRef.current,
        );
        dispatch({ type: "STEP_SUCCESS", index, result, contextPatch });
      } catch (err: any) {
        if (!mountedRef.current) return;
        dispatch({
          type: "STEP_FAILED",
          index,
          error: err?.message ?? String(err),
        });
      }
    },
    [scenario.steps],
  );

  // Auto-execute chain: when currentStepIndex advances and next step is autoExecute
  const runStepRef = useRef(runStep);
  runStepRef.current = runStep;

  useEffect(() => {
    const nextIdx = state.currentStepIndex;
    if (nextIdx >= scenario.steps.length) return;
    if (state.isRunning) return;
    if (state.steps[nextIdx].status !== "pending") return;

    const nextStep = scenario.steps[nextIdx];
    if (nextStep.autoExecute || nextStep.type === "wait") {
      // Small delay so the UI can render the previous success state
      const timer = setTimeout(() => {
        if (mountedRef.current) {
          runStepRef.current(nextIdx);
        }
      }, 150);
      return () => clearTimeout(timer);
    }
  }, [
    state.currentStepIndex,
    state.isRunning,
    state.steps,
    scenario.steps,
  ]);

  const reset = useCallback(() => {
    dispatch({
      type: "RESET",
      context: baseContext,
      stepCount: scenario.steps.length,
    });
  }, [baseContext, scenario.steps.length]);

  const allDone =
    state.currentStepIndex >= scenario.steps.length &&
    state.steps.every((s) => s.status === "success");

  const hasFailed = state.steps.some((s) => s.status === "failed");

  return { state, runStep, reset, allDone, hasFailed };
}
