import { apiFetch } from "../../api/client";

export interface ScenarioContext {
  tenantId: string;
  buyerId: string;
  buyerRef: string;
  [key: string]: unknown;
}

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

export async function ensureMode(
  tenantId: string,
  target: "guard" | "observe",
): Promise<{ mode: string }> {
  const result = await apiFetch<{ mode: string }>(
    `/api/tenants/${tenantId}/mode`,
    { method: "POST" },
  );
  if (result.mode === target) return result;
  // toggled the wrong way — toggle again
  return apiFetch<{ mode: string }>(`/api/tenants/${tenantId}/mode`, {
    method: "POST",
  });
}

export function sleep(ms: number): Promise<void> {
  return new Promise((r) => setTimeout(r, ms));
}

/* ------------------------------------------------------------------ */
/*  API wrappers                                                       */
/* ------------------------------------------------------------------ */

export async function createBatch(
  ctx: ScenarioContext,
  count: number,
  minutes: number,
  batchId: string,
) {
  return apiFetch<{
    batch_id: string;
    count: number;
    total_minutes: string;
    seal_count: number;
    forward: string;
    forward_status: string;
  }>("/api/voicenow/batches", {
    method: "POST",
    body: JSON.stringify({
      buyer_ref: ctx.buyerRef,
      count,
      minutes,
      project: "support-assist",
      batch_id: batchId,
      api_key_id: "key_a91",
      ip: "203.0.113.24",
    }),
  });
}

export async function createJob(ctx: ScenarioContext) {
  return apiFetch<{
    job_id: string;
    seal_id: string;
    seal_hash: string;
    forward: string;
    forward_status: string;
    status: string;
  }>("/api/voicenow/jobs", {
    method: "POST",
    body: JSON.stringify({
      buyer_ref: ctx.buyerRef,
      minutes: 5,
      project: "support-assist",
      filename: "scenario_test.mp3",
    }),
  });
}

export async function fireRetryBug(batchId: string) {
  return apiFetch<{
    identifier: string;
    status: string;
    mode: string;
    reason?: string;
  }>("/api/voicenow/admin/retry-bug", {
    method: "POST",
    body: JSON.stringify({ batch_id: batchId }),
  });
}

export async function runReconcile(buyerId: string) {
  return apiFetch<{
    id: string;
    status: string;
    ledger_minutes: number;
    forwarded_minutes: number;
    stripe_minutes: number | null;
    preview_total_cents: number | null;
    expected_cents: number;
    risk_score: number;
    findings_count: number;
  }>(`/api/buyers/${buyerId}/reconcile`, { method: "POST" });
}

export async function fetchReconLatest(buyerId: string) {
  return apiFetch<{
    latest_run: {
      id: string;
      status: string;
      ledger_minutes: number;
      stripe_minutes: number | null;
      risk_score: number;
    } | null;
    findings: {
      id: string;
      type: string;
      delta_minutes: number;
      delta_cents: number;
      identifiers: string[];
      proposed_action: string;
      status: string;
    }[];
  }>(`/api/buyers/${buyerId}/reconcile/latest`);
}

export async function approveFinding(
  findingId: string,
  action: string,
) {
  return apiFetch<{ status: string }>(
    `/api/findings/${findingId}/approve`,
    {
      method: "POST",
      body: JSON.stringify({
        action,
        approver: "scenario_runner",
        reason: "Automated scenario test",
      }),
    },
  );
}

export async function tamperSeal(sealId: string, minutes: number) {
  return apiFetch<{
    status: string;
    seal_id: string;
    original_minutes: string;
    tampered_minutes: string;
  }>("/api/voicenow/admin/tamper", {
    method: "POST",
    body: JSON.stringify({ seal_id: sealId, minutes }),
  });
}

export async function untamperSeal(sealId: string) {
  return apiFetch<{ status: string; seal_id: string }>(
    `/api/voicenow/admin/untamper?seal_id=${sealId}`,
    { method: "POST" },
  );
}

export async function verifyChain(buyerId: string) {
  return apiFetch<{
    ok: boolean;
    checked: number;
    message: string;
    total_seals: number;
    local_mismatches: {
      seal_id: string;
      seq: number;
      diffs: Record<string, { local: string; notary: string }>;
    }[];
  }>(`/api/buyers/${buyerId}/verify-chain`, { method: "POST" });
}
