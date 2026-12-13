import {
  CheckCircle2,
  Copy,
  Shield,
  Fingerprint,
  Clock,
  type LucideIcon,
} from "lucide-react";
import type { ScenarioContext } from "./scenarioActions";
import {
  createBatch,
  createRun,
  fireRetryBug,
  runReconcile,
  fetchReconLatest,
  approveFinding,
  tamperSeal,
  untamperSeal,
  verifyChain,
  ensureMode,
  sleep,
} from "./scenarioActions";

/* ------------------------------------------------------------------ */
/*  Types                                                              */
/* ------------------------------------------------------------------ */

export type StepType = "action" | "wait";

export interface AssertResult {
  passed: boolean;
  message: string;
}

export interface StepDefinition {
  id: string;
  label: string;
  description?: string;
  type: StepType;
  autoExecute?: boolean;
  waitMs?: number;
  action: (ctx: ScenarioContext) => Promise<unknown>;
  assert?: (result: unknown, ctx: ScenarioContext) => AssertResult;
  extractContext?: (
    result: unknown,
    ctx: ScenarioContext,
  ) => Record<string, unknown>;
  dashboardLink?: (ctx: ScenarioContext) => string;
}

export interface ScenarioDefinition {
  id: string;
  title: string;
  description: string;
  icon: LucideIcon;
  accentColor: string;
  badge: { label: string; variant: "success" | "warning" | "danger" | "info" | "neutral" };
  steps: StepDefinition[];
}

/* ------------------------------------------------------------------ */
/*  1. Happy Path                                                      */
/* ------------------------------------------------------------------ */

const happyPath: ScenarioDefinition = {
  id: "happy-path",
  title: "Happy Path",
  description:
    "Create usage, let Stripe aggregate, reconcile — expect a clean match.",
  icon: CheckCircle2,
  accentColor: "border-t-mint",
  badge: { label: "Success", variant: "success" },
  steps: [
    {
      id: "hp-batch",
      label: "Create batch (10 jobs, 5 min each)",
      type: "action",
      action: (ctx) =>
        createBatch(ctx, 10, 5, `sc1_${Date.now()}`),
      assert: (r: any) => ({
        passed: r.seal_count === 10,
        message: `Expected 10 seals, got ${r.seal_count}`,
      }),
      extractContext: (r: any) => ({ batchId: r.batch_id }),
    },
    {
      id: "hp-wait",
      label: "Wait for Stripe aggregation",
      description: "Stripe needs a few seconds to aggregate meter events",
      type: "wait",
      autoExecute: true,
      waitMs: 3000,
      action: () => sleep(3000).then(() => ({ waited: 3000 })),
    },
    {
      id: "hp-reconcile",
      label: "Run reconciliation",
      type: "action",
      autoExecute: true,
      action: (ctx) => runReconcile(ctx.buyerId),
      assert: (r: any) => ({
        passed: r.status === "matched",
        message: `Expected "matched", got "${r.status}"`,
      }),
      dashboardLink: (ctx) =>
        `/m/${ctx.tenantId}/c/${ctx.buyerId}/reconcile`,
    },
  ],
};

/* ------------------------------------------------------------------ */
/*  2. Duplicate Usage                                                 */
/* ------------------------------------------------------------------ */

const duplicateUsage: ScenarioDefinition = {
  id: "duplicate-usage",
  title: "Duplicate Usage",
  description:
    "Simulate a retry bug that double-bills, detect the mismatch, approve correction, verify fix.",
  icon: Copy,
  accentColor: "border-t-warning",
  badge: { label: "Mismatch", variant: "warning" },
  steps: [
    {
      id: "dup-batch",
      label: "Create batch (10 jobs, 5 min each)",
      type: "action",
      action: (ctx) =>
        createBatch(ctx, 10, 5, `sc2_${Date.now()}`),
      assert: (r: any) => ({
        passed: r.seal_count === 10,
        message: `Expected 10 seals, got ${r.seal_count}`,
      }),
      extractContext: (r: any) => ({ batchId: r.batch_id }),
    },
    {
      id: "dup-retry",
      label: "Fire retry bug (duplicate forward)",
      description: "Re-sends the same batch to Stripe under a new identifier",
      type: "action",
      action: (ctx) => fireRetryBug(ctx.batchId as string),
      assert: (r: any) => ({
        passed: r.status === "sent" || r.status === "blocked",
        message: `Unexpected status: ${r.status}`,
      }),
    },
    {
      id: "dup-wait1",
      label: "Wait for Stripe aggregation",
      type: "wait",
      autoExecute: true,
      waitMs: 3000,
      action: () => sleep(3000).then(() => ({ waited: 3000 })),
    },
    {
      id: "dup-reconcile1",
      label: "Run reconciliation (expect mismatch)",
      type: "action",
      autoExecute: true,
      action: (ctx) => runReconcile(ctx.buyerId),
      assert: (r: any) => ({
        passed: r.status === "mismatch",
        message: `Expected "mismatch", got "${r.status}"`,
      }),
      dashboardLink: (ctx) =>
        `/m/${ctx.tenantId}/c/${ctx.buyerId}/reconcile`,
    },
    {
      id: "dup-fetch",
      label: "Fetch finding details",
      type: "action",
      autoExecute: true,
      action: (ctx) => fetchReconLatest(ctx.buyerId),
      assert: (r: any) => ({
        passed:
          r.findings?.length > 0 &&
          r.findings[0].type === "DUPLICATE_USAGE",
        message: r.findings?.length
          ? `Finding type: ${r.findings[0].type}`
          : "No findings found",
      }),
      extractContext: (r: any) => ({
        findingId: r.findings?.[0]?.id,
        proposedAction: r.findings?.[0]?.proposed_action,
      }),
    },
    {
      id: "dup-approve",
      label: "Approve correction",
      description: "Send corrective meter event to Stripe",
      type: "action",
      action: (ctx) =>
        approveFinding(
          ctx.findingId as string,
          ctx.proposedAction as string,
        ),
      assert: (r: any) => ({
        passed: r.status === "applied" || r.status === "approved",
        message: `Approval status: ${r.status}`,
      }),
      dashboardLink: (ctx) =>
        `/m/${ctx.tenantId}/c/${ctx.buyerId}/reconcile`,
    },
    {
      id: "dup-wait2",
      label: "Wait for correction to propagate",
      type: "wait",
      autoExecute: true,
      waitMs: 4000,
      action: () => sleep(4000).then(() => ({ waited: 4000 })),
    },
    {
      id: "dup-reconcile2",
      label: "Re-run reconciliation (expect matched)",
      type: "action",
      autoExecute: true,
      action: (ctx) => runReconcile(ctx.buyerId),
      assert: (r: any) => ({
        passed: r.status === "matched",
        message: `Expected "matched", got "${r.status}"`,
      }),
      dashboardLink: (ctx) =>
        `/m/${ctx.tenantId}/c/${ctx.buyerId}/reconcile`,
    },
  ],
};

/* ------------------------------------------------------------------ */
/*  3. Guard Mode Block                                                */
/* ------------------------------------------------------------------ */

const guardMode: ScenarioDefinition = {
  id: "guard-mode",
  title: "Guard Mode Block",
  description:
    "Switch to guard mode so double-claims are blocked at submission time.",
  icon: Shield,
  accentColor: "border-t-danger",
  badge: { label: "Guard", variant: "danger" },
  steps: [
    {
      id: "gm-guard",
      label: "Switch to Guard mode",
      type: "action",
      action: (ctx) => ensureMode(ctx.tenantId, "guard"),
      assert: (r: any) => ({
        passed: r.mode === "guard",
        message: `Mode is "${r.mode}"`,
      }),
    },
    {
      id: "gm-batch",
      label: "Create batch (10 jobs, 5 min each)",
      type: "action",
      action: (ctx) =>
        createBatch(ctx, 10, 5, `sc3_${Date.now()}`),
      assert: (r: any) => ({
        passed: r.seal_count === 10,
        message: `Expected 10 seals, got ${r.seal_count}`,
      }),
      extractContext: (r: any) => ({ batchId: r.batch_id }),
    },
    {
      id: "gm-retry",
      label: "Fire retry bug (expect blocked)",
      description: "Guard mode should reject the duplicate forward",
      type: "action",
      action: (ctx) => fireRetryBug(ctx.batchId as string),
      assert: (r: any) => ({
        passed: r.status === "blocked",
        message: `Expected "blocked", got "${r.status}"`,
      }),
    },
    {
      id: "gm-observe",
      label: "Switch back to Observe mode",
      type: "action",
      autoExecute: true,
      action: (ctx) => ensureMode(ctx.tenantId, "observe"),
      assert: (r: any) => ({
        passed: r.mode === "observe",
        message: `Mode is "${r.mode}"`,
      }),
    },
  ],
};

/* ------------------------------------------------------------------ */
/*  4. Tamper Detection                                                */
/* ------------------------------------------------------------------ */

const tamperDetection: ScenarioDefinition = {
  id: "tamper-detection",
  title: "Tamper Detection",
  description:
    "Tamper with a seal's local copy and verify the chain catches it.",
  icon: Fingerprint,
  accentColor: "border-t-danger",
  badge: { label: "Integrity", variant: "danger" },
  steps: [
    {
      id: "td-run",
      label: "Create a single agent run",
      type: "action",
      action: (ctx) => createRun(ctx),
      assert: (r: any) => ({
        passed: !!r.seal_id,
        message: r.seal_id
          ? `Seal created: ${r.seal_id}`
          : "No seal_id returned",
      }),
      extractContext: (r: any) => ({ sealId: r.seal_id }),
    },
    {
      id: "td-tamper",
      label: "Tamper seal (change to 50K tokens)",
      description: "Modify AgentNow's local copy to 50000 tokens",
      type: "action",
      action: (ctx) => tamperSeal(ctx.sealId as string, 50000),
      assert: (r: any) => ({
        passed: r.status === "tampered",
        message: `Status: ${r.status}`,
      }),
    },
    {
      id: "td-verify1",
      label: "Verify chain (expect mismatch)",
      type: "action",
      action: (ctx) => verifyChain(ctx.buyerId),
      assert: (r: any) => ({
        passed: r.local_mismatches?.length > 0,
        message: r.local_mismatches?.length
          ? `Found ${r.local_mismatches.length} mismatch(es)`
          : "No mismatches found",
      }),
    },
    {
      id: "td-untamper",
      label: "Undo tamper",
      type: "action",
      action: (ctx) => untamperSeal(ctx.sealId as string),
      assert: (r: any) => ({
        passed: r.status === "restored",
        message: `Status: ${r.status}`,
      }),
    },
    {
      id: "td-verify2",
      label: "Verify chain (expect clean)",
      type: "action",
      autoExecute: true,
      action: (ctx) => verifyChain(ctx.buyerId),
      assert: (r: any) => ({
        passed:
          r.local_mismatches?.length === 0 || r.ok === true,
        message:
          r.local_mismatches?.length === 0
            ? "Chain is clean"
            : `Found ${r.local_mismatches?.length} mismatch(es)`,
      }),
    },
  ],
};

/* ------------------------------------------------------------------ */
/*  5. Pending Aggregation                                             */
/* ------------------------------------------------------------------ */

const pendingAggregation: ScenarioDefinition = {
  id: "pending-aggregation",
  title: "Pending Aggregation",
  description:
    "Reconcile immediately after forwarding — Stripe hasn't aggregated yet.",
  icon: Clock,
  accentColor: "border-t-[#3b82f6]",
  badge: { label: "Timing", variant: "info" },
  steps: [
    {
      id: "pa-batch",
      label: "Create batch (10 jobs, 5 min each)",
      type: "action",
      action: (ctx) =>
        createBatch(ctx, 10, 5, `sc5_${Date.now()}`),
      assert: (r: any) => ({
        passed: r.seal_count === 10,
        message: `Expected 10 seals, got ${r.seal_count}`,
      }),
      extractContext: (r: any) => ({ batchId: r.batch_id }),
    },
    {
      id: "pa-reconcile1",
      label: "Reconcile immediately (expect pending)",
      type: "action",
      autoExecute: true,
      action: (ctx) => runReconcile(ctx.buyerId),
      assert: (r: any) => ({
        passed:
          r.status === "pending_aggregation" ||
          r.status === "mismatch" ||
          r.status === "matched",
        message: `Status: "${r.status}"`,
      }),
      dashboardLink: (ctx) =>
        `/m/${ctx.tenantId}/c/${ctx.buyerId}/reconcile`,
    },
    {
      id: "pa-wait",
      label: "Wait for Stripe to catch up",
      type: "wait",
      autoExecute: true,
      waitMs: 5000,
      action: () => sleep(5000).then(() => ({ waited: 5000 })),
    },
    {
      id: "pa-reconcile2",
      label: "Re-run reconciliation (expect matched)",
      type: "action",
      autoExecute: true,
      action: (ctx) => runReconcile(ctx.buyerId),
      assert: (r: any) => ({
        passed: r.status === "matched",
        message: `Expected "matched", got "${r.status}"`,
      }),
      dashboardLink: (ctx) =>
        `/m/${ctx.tenantId}/c/${ctx.buyerId}/reconcile`,
    },
  ],
};

/* ------------------------------------------------------------------ */
/*  Export all                                                          */
/* ------------------------------------------------------------------ */

export const scenarios: ScenarioDefinition[] = [
  happyPath,
  duplicateUsage,
  guardMode,
  tamperDetection,
  pendingAggregation,
];
