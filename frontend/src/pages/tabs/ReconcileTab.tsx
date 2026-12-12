import { useParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import { money, minutes as fmtMinutes } from "../../lib/format";
import { RefreshCw, AlertTriangle, Check, X, Scale } from "lucide-react";
import { useState } from "react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { GuardrailSentence } from "@/components/shared/GuardrailSentence";
import { RiskGauge } from "@/components/shared/RiskGauge";
import { EmptyState } from "@/components/shared/EmptyState";
import { PulseTransition } from "@/components/motion/PulseTransition";
import { SlideIn } from "@/components/motion/SlideIn";
import { CountUp } from "@/components/motion/CountUp";

function FindingActions({
  findingId,
  proposedAction,
  identifiers,
}: {
  findingId: string;
  proposedAction: string;
  identifiers: string[];
}) {
  const qc = useQueryClient();
  const [approver] = useState(
    () => localStorage.getItem("pou_approver") || "demo_user"
  );

  const approve = useMutation({
    mutationFn: () =>
      apiFetch(`/api/findings/${findingId}/approve`, {
        method: "POST",
        body: JSON.stringify({
          action: proposedAction,
          approver,
          reason: "",
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reconcile"] }),
  });

  const reject = useMutation({
    mutationFn: () =>
      apiFetch(`/api/findings/${findingId}/reject`, {
        method: "POST",
        body: JSON.stringify({
          action: "reject",
          approver,
          reason: "Not applicable",
        }),
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reconcile"] }),
  });

  return (
    <div className="mt-3 pt-3 border-t border-dark-border flex items-center gap-3">
      <span className="text-xs text-t-muted">
        Proposed: {proposedAction} ({identifiers.join(", ")})
      </span>
      <div className="ml-auto flex gap-2">
        <Button
          size="sm"
          variant="primary"
          onClick={() => approve.mutate()}
          disabled={approve.isPending}
        >
          <Check className="w-3 h-3" /> Approve
        </Button>
        <Button
          size="sm"
          variant="secondary"
          onClick={() => reject.mutate()}
          disabled={reject.isPending}
        >
          <X className="w-3 h-3" /> Reject
        </Button>
      </div>
    </div>
  );
}

interface ReconData {
  latest_run: {
    id: string;
    status: string;
    ledger_minutes: number;
    forwarded_minutes: number;
    stripe_minutes: number | null;
    preview_usage_cents: number | null;
    preview_total_cents: number | null;
    expected_cents: number;
    risk_score: number;
    risk_features: Record<string, { value: number; points: number }>;
    risk_ai: {
      sentences: { text: string; guardrail_status: string }[];
    } | null;
    created_at: string;
  } | null;
  findings: {
    id: string;
    type: string;
    delta_minutes: number;
    delta_cents: number;
    identifiers: string[];
    proposed_action: string;
    status: string;
    ai_output: {
      sentences: {
        text: string;
        claim_type: string;
        seal_ids: string[];
        stripe_refs: string[];
        guardrail_status?: string;
      }[];
    } | null;
    guardrail: {
      sentences: { status: string; reasons: string[] }[];
    } | null;
  }[];
}

export default function ReconcileTab() {
  const { buyerId = "" } = useParams();
  const qc = useQueryClient();

  const { data, isLoading } = useQuery<ReconData>({
    queryKey: ["reconcile", buyerId],
    queryFn: () => apiFetch(`/api/buyers/${buyerId}/reconcile/latest`),
    refetchInterval: 2000,
  });

  const runReconcile = useMutation({
    mutationFn: () =>
      apiFetch(`/api/buyers/${buyerId}/reconcile`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["reconcile"] }),
  });

  const run = data?.latest_run;

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-24" />
        <div className="grid grid-cols-3 gap-4">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      </div>
    );
  }

  if (!run) {
    return (
      <EmptyState
        icon={Scale}
        title="Not checked yet"
        description="Run reconcile to compare ProofOfUse's sealed usage with Stripe."
        action={{
          label: "Run reconcile",
          onClick: () => runReconcile.mutate(),
        }}
      />
    );
  }

  const matched = run.status === "matched";

  return (
    <div className="space-y-6">
      {/* Run button */}
      <div className="flex items-center justify-between">
        <span className="text-xs text-t-muted">
          Last run: {new Date(run.created_at).toLocaleString()}
        </span>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => runReconcile.mutate()}
          disabled={runReconcile.isPending}
        >
          <RefreshCw
            className={`w-3.5 h-3.5 ${runReconcile.isPending ? "animate-spin" : ""}`}
          />
          Run reconcile
        </Button>
      </div>

      {/* Three number cards with PulseTransition */}
      <div className="grid grid-cols-[1fr_auto_1fr_auto_1fr] gap-4 items-center">
        <PulseTransition matched={matched}>
          <div className="p-5">
            <p className="text-xs font-medium text-t-muted uppercase tracking-wider mb-1">
              Sealed by ProofOfUse
            </p>
            <CountUp
              value={run.ledger_minutes}
              format={fmtMinutes}
              className="text-2xl font-semibold text-t-primary"
            />
            <p className="text-xs text-t-muted mt-1">
              expected {money(run.expected_cents)}
            </p>
          </div>
        </PulseTransition>

        <span className="text-lg font-bold text-t-muted">
          {matched ? "=" : "≠"}
        </span>

        <PulseTransition matched={matched}>
          <div className="p-5">
            <p className="text-xs font-medium text-t-muted uppercase tracking-wider mb-1">
              Stripe meter
            </p>
            <CountUp
              value={run.stripe_minutes ?? 0}
              format={(n) =>
                run.stripe_minutes !== null ? fmtMinutes(n) : "—"
              }
              className="text-2xl font-semibold text-t-primary"
            />
            {!matched && run.stripe_minutes !== null && (
              <p className="text-xs text-danger font-semibold mt-1">
                +{fmtMinutes(run.stripe_minutes - run.ledger_minutes)}
              </p>
            )}
          </div>
        </PulseTransition>

        <span className="text-lg text-t-muted">→</span>

        <PulseTransition matched={matched}>
          <div className="p-5">
            <p className="text-xs font-medium text-t-muted uppercase tracking-wider mb-1">
              Invoice preview
            </p>
            <CountUp
              value={run.preview_total_cents ?? 0}
              format={(n) =>
                run.preview_total_cents !== null ? money(n) : "—"
              }
              className="text-2xl font-semibold text-t-primary"
            />
            {!matched && run.preview_total_cents !== null && (
              <p className="text-xs text-danger font-semibold mt-1">
                +{money(run.preview_total_cents - run.expected_cents)} vs
                expected
              </p>
            )}
          </div>
        </PulseTransition>
      </div>

      {/* Findings */}
      {data?.findings?.map((f, idx) => (
        <SlideIn key={f.id} direction="up" delay={idx * 0.05}>
          <Card>
            <CardContent className="pt-5">
              <div className="flex items-center gap-2 mb-4">
                <AlertTriangle className="w-4 h-4 text-warning" />
                <span className="font-semibold text-sm text-t-primary">
                  {f.type}
                </span>
                <span className="text-xs text-danger font-medium">
                  +{fmtMinutes(f.delta_minutes)} · +{money(f.delta_cents)}
                </span>
                <StatusBadge status={f.status} className="ml-auto" />
              </div>

              {/* AI sentences with GuardrailSentence */}
              <div className="space-y-2">
                {f.ai_output?.sentences?.map((s, i) => {
                  const g = f.guardrail?.sentences?.[i];
                  const status = g?.status || "green";
                  return (
                    <GuardrailSentence
                      key={i}
                      text={s.text}
                      status={status}
                      reasons={g?.reasons}
                      citations={{
                        seal_ids: s.seal_ids,
                        stripe_refs: s.stripe_refs,
                      }}
                      included={status !== "red"}
                    />
                  );
                })}
              </div>

              {f.status === "open" && (
                <FindingActions
                  findingId={f.id}
                  proposedAction={f.proposed_action}
                  identifiers={f.identifiers}
                />
              )}
            </CardContent>
          </Card>
        </SlideIn>
      ))}

      {/* Risk gauge */}
      <Card>
        <CardHeader>
          <CardTitle>Dispute risk</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-8">
            <RiskGauge score={run.risk_score} />
            <div className="flex-1">
              {run.risk_features && (
                <div className="flex flex-wrap gap-2">
                  {Object.entries(run.risk_features).map(([key, feat]) =>
                    feat.points > 0 ? (
                      <Badge key={key} variant="neutral">
                        +{feat.points} {key.replace(/_/g, " ")}
                      </Badge>
                    ) : null
                  )}
                </div>
              )}
              {run.risk_ai?.sentences && (
                <div className="mt-3 space-y-1.5">
                  {run.risk_ai.sentences.map((s, i) => (
                    <GuardrailSentence
                      key={i}
                      text={s.text}
                      status={s.guardrail_status || "green"}
                    />
                  ))}
                </div>
              )}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
