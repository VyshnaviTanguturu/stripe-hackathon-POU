import { useParams, NavLink } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { money, shortDate, formatNumber } from "../lib/format";
import { cn } from "../lib/cn";
import {
  ArrowLeft,
  Shield,
  ShieldCheck,
  AlertTriangle,
  Send,
  Sparkles,
  PackageCheck,
  ChevronDown,
  Eye,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { GuardrailSentence } from "@/components/shared/GuardrailSentence";
import { WinStrengthMeter } from "@/components/shared/WinStrengthMeter";
import { SealDrawer } from "@/components/shared/SealDrawer";
import { ConfirmDialog } from "@/components/shared/ConfirmDialog";
import { ProgressRing } from "@/components/motion/ProgressRing";
import { SlideIn } from "@/components/motion/SlideIn";

interface EvidenceItem {
  id: string;
  stripe_field: string;
  position: number;
  text: string;
  claim_type: string;
  citations: { seal_ids: string[]; stripe_refs: string[] };
  source: string;
  guardrail_status: string;
  guardrail_reasons: string[];
  included: boolean;
}

interface DisputeData {
  id: string;
  tenant_id: string;
  buyer_id: string;
  charge_id: string;
  amount_cents: number;
  currency: string;
  reason: string;
  stripe_status: string;
  due_by: string | null;
  smart_status: string | null;
  smart_recommended: Record<string, unknown> | null;
  plan: Record<string, string[]> | null;
  staged_at: string | null;
  submitted_at: string | null;
  outcome: string | null;
  created_at: string;
  evidence_items: EvidenceItem[];
  win_strength: { strength: "strong" | "medium" | "weak"; reason: string };
  summary: {
    sealed_minutes: number;
    seal_count: number;
    chain_status: string;
    evidence_count: number;
  };
}

const FIELD_EXPLANATIONS: Record<string, string> = {
  customer_name: "Identifies the customer who authorized the charge",
  customer_email_address:
    "Confirms the customer's contact used during service",
  product_description: "Describes the service that was delivered",
  service_documentation:
    "Proves the service was provided with sealed evidence",
  service_date: "Establishes when the service was delivered",
  shipping_documentation: "Proves digital delivery of service output",
  access_activity_log: "Shows the customer actively used the service",
  duplicate_charge_documentation:
    "Demonstrates each charge is for a distinct period",
  duplicate_charge_explanation: "Explains why the charges are not duplicates",
  refund_refusal_explanation: "Justifies why a refund is not warranted",
  customer_communication: "Shows correspondence with the customer",
  uncategorized_text: "Additional supporting evidence",
};

function humanizeField(field: string): string {
  return field
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function DisputeDetail() {
  const { tenantId = "voicenow", disputeId = "" } = useParams();
  const qc = useQueryClient();

  // Drawer & dialog state
  const [selectedSealId, setSelectedSealId] = useState<string | null>(null);
  const [sealDrawerOpen, setSealDrawerOpen] = useState(false);
  const [confirmSubmitOpen, setConfirmSubmitOpen] = useState(false);
  const [previewOpen, setPreviewOpen] = useState(false);

  const { data: dispute, isLoading } = useQuery<DisputeData>({
    queryKey: ["dispute", disputeId],
    queryFn: () => apiFetch(`/api/disputes/${disputeId}`),
    refetchInterval: 3000,
  });

  const generateEvidence = useMutation({
    mutationFn: () =>
      apiFetch(`/api/disputes/${disputeId}/generate-evidence`, {
        method: "POST",
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dispute"] }),
  });

  const stage = useMutation({
    mutationFn: () =>
      apiFetch(`/api/disputes/${disputeId}/stage`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dispute"] }),
  });

  const submit = useMutation({
    mutationFn: () =>
      apiFetch(`/api/disputes/${disputeId}/submit`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["dispute"] });
      toast.success(
        `Evidence submitted to Stripe at ${new Date().toLocaleTimeString()}`
      );
    },
  });

  if (isLoading || !dispute) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-32" />
        <Skeleton className="h-20" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  // Group evidence by stripe_field
  const grouped: Record<string, EvidenceItem[]> = {};
  for (const item of dispute.evidence_items) {
    if (!grouped[item.stripe_field]) grouped[item.stripe_field] = [];
    grouped[item.stripe_field].push(item);
  }

  // Build preview payload from included items
  const previewPayload: Record<string, string> = {};
  for (const item of dispute.evidence_items.filter((it) => it.included)) {
    if (!previewPayload[item.stripe_field]) previewPayload[item.stripe_field] = "";
    previewPayload[item.stripe_field] +=
      (previewPayload[item.stripe_field] ? "\n" : "") + item.text;
  }

  const evidenceCount = dispute.evidence_items.length;
  const submissionProgress = dispute.submitted_at
    ? 100
    : dispute.staged_at
      ? 75
      : evidenceCount > 0
        ? 40
        : 0;

  const handleSealClick = (sealId: string) => {
    setSelectedSealId(sealId);
    setSealDrawerOpen(true);
  };

  return (
    <div>
      <NavLink
        to={`/m/${tenantId}/c/${dispute.buyer_id}/disputes`}
        className="inline-flex items-center gap-1.5 text-sm text-t-muted hover:text-t-primary transition-colors mb-4"
      >
        <ArrowLeft className="w-3.5 h-3.5" /> Back to disputes
      </NavLink>

      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-semibold flex items-center gap-2 text-t-primary">
            <AlertTriangle className="w-5 h-5 text-danger" />
            Dispute{" "}
            <span className="text-danger tabular-nums">
              {money(dispute.amount_cents)}
            </span>
          </h1>
          <div className="text-sm text-t-muted mt-1 flex items-center gap-2">
            <span className="capitalize">
              {dispute.reason.replace(/_/g, " ")}
            </span>
            <span className="text-dark-border">·</span>
            <span className="font-mono text-xs">{dispute.charge_id}</span>
            <span className="text-dark-border">·</span>
            <span>
              {dispute.due_by
                ? `Due ${shortDate(dispute.due_by)}`
                : "No deadline"}
            </span>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <ProgressRing progress={submissionProgress} size={32} />
          <StatusBadge status={dispute.stripe_status} />
        </div>
      </div>

      {/* Evidence Summary Card */}
      {dispute.summary && (
        <SlideIn direction="down">
          <Card className="mb-6">
            <CardContent className="pt-5">
              <div className="grid grid-cols-5 gap-4">
                <div>
                  <p className="text-xs text-t-muted uppercase tracking-wider mb-1">
                    Reason
                  </p>
                  <p className="text-sm font-medium text-t-primary capitalize">
                    {dispute.reason.replace(/_/g, " ")}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-t-muted uppercase tracking-wider mb-1">
                    Win Strength
                  </p>
                  {dispute.win_strength && (
                    <WinStrengthMeter
                      strength={dispute.win_strength.strength}
                      reason={dispute.win_strength.reason}
                    />
                  )}
                </div>
                <div>
                  <p className="text-xs text-t-muted uppercase tracking-wider mb-1">
                    Sealed Minutes
                  </p>
                  <p className="text-sm font-semibold text-mint tabular-nums">
                    {formatNumber(dispute.summary.sealed_minutes)}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-t-muted uppercase tracking-wider mb-1">
                    Seals Verified
                  </p>
                  <p className="text-sm font-semibold text-mint tabular-nums">
                    {dispute.summary.seal_count}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-t-muted uppercase tracking-wider mb-1">
                    Chain Status
                  </p>
                  <div className="flex items-center gap-1">
                    <ShieldCheck className="w-4 h-4 text-mint" />
                    <span className="text-sm text-mint">
                      {dispute.summary.chain_status}
                    </span>
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>
        </SlideIn>
      )}

      {/* Smart Disputes badge */}
      {dispute.smart_status && (
        <SlideIn direction="up">
          <div className="bg-[#7C3AED]/10 border border-[#7C3AED]/20 rounded-xl p-3 mb-4 flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-[#A78BFA]" />
            <span className="text-sm text-t-primary">
              <span className="font-semibold text-[#A78BFA]">
                Smart Disputes:
              </span>{" "}
              {dispute.smart_status}
            </span>
          </div>
        </SlideIn>
      )}

      {/* Evidence items — collapsible groups by Stripe field */}
      <div className="space-y-3">
        {Object.entries(grouped).map(([field, items]) => (
          <CollapsibleEvidenceGroup
            key={field}
            field={field}
            items={items}
            explanation={
              FIELD_EXPLANATIONS[field] || "Supporting evidence"
            }
            onSealClick={handleSealClick}
          />
        ))}
      </div>

      {/* Preview what Stripe sees */}
      {Object.keys(previewPayload).length > 0 && (
        <Card className="mt-4">
          <CardContent className="pt-5">
            <button
              onClick={() => setPreviewOpen(!previewOpen)}
              className="flex items-center gap-2 w-full text-left"
            >
              <Eye className="w-4 h-4 text-t-muted" />
              <span className="text-xs font-medium text-t-muted uppercase tracking-wider">
                Preview what Stripe sees
              </span>
              <ChevronDown
                className={cn(
                  "w-4 h-4 text-t-muted ml-auto transition-transform",
                  previewOpen && "rotate-180"
                )}
              />
            </button>
            {previewOpen && (
              <div className="mt-3 space-y-3 font-mono text-xs bg-dark-surface rounded-lg p-4 border border-dark-border">
                <div className="text-t-muted mb-2">
                  {"{"} evidence: {"{"}
                </div>
                {Object.entries(previewPayload).map(([field, text]) => (
                  <div key={field} className="pl-4">
                    <span className="text-mint">{field}</span>
                    <span className="text-t-muted">: </span>
                    <span className="text-t-primary whitespace-pre-wrap">
                      {JSON.stringify(text)}
                    </span>
                  </div>
                ))}
                <div className="text-t-muted">
                  {"}"}, submit: true {"}"}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Actions */}
      <div className="flex gap-3 mt-6">
        <Button
          variant="primary"
          onClick={() => generateEvidence.mutate()}
          disabled={generateEvidence.isPending}
        >
          <Shield className="w-4 h-4" />
          {generateEvidence.isPending
            ? "Generating..."
            : "Generate AI evidence"}
        </Button>
        <Button
          variant="secondary"
          onClick={() => stage.mutate()}
          disabled={stage.isPending || dispute.evidence_items.length === 0}
        >
          <PackageCheck className="w-4 h-4" />
          {stage.isPending ? "Staging..." : "Stage evidence"}
        </Button>
        <Button
          variant="primary"
          onClick={() => setConfirmSubmitOpen(true)}
          disabled={submit.isPending || !dispute.staged_at}
        >
          <Send className="w-4 h-4" />
          {submit.isPending ? "Submitting..." : "Submit to Stripe"}
        </Button>
      </div>

      {/* Outcome */}
      {dispute.outcome && (
        <SlideIn direction="up" className="mt-4">
          <div
            className={`p-4 rounded-xl text-sm font-semibold ${
              dispute.outcome === "won"
                ? "bg-mint/10 border border-mint/20 text-mint"
                : "bg-danger/10 border border-danger/20 text-danger"
            }`}
          >
            Outcome: {dispute.outcome}
          </div>
        </SlideIn>
      )}

      {/* Confirm Submit Dialog */}
      <ConfirmDialog
        open={confirmSubmitOpen}
        onOpenChange={setConfirmSubmitOpen}
        title="Submit evidence to Stripe?"
        description={`This will submit ${Object.keys(previewPayload).length} evidence fields for the ${money(dispute.amount_cents)} dispute. This action cannot be undone.`}
        confirmLabel="Submit evidence"
        onConfirm={() => submit.mutate()}
      />

      {/* Seal Detail Drawer */}
      <SealDrawer
        sealId={selectedSealId}
        open={sealDrawerOpen}
        onOpenChange={setSealDrawerOpen}
      />
    </div>
  );
}

/* ===== Collapsible Evidence Group ===== */

function CollapsibleEvidenceGroup({
  field,
  items,
  explanation,
  onSealClick,
}: {
  field: string;
  items: EvidenceItem[];
  explanation: string;
  onSealClick: (sealId: string) => void;
}) {
  const [open, setOpen] = useState(true);

  return (
    <Card>
      <CardContent className="pt-5">
        <button
          onClick={() => setOpen(!open)}
          className="flex items-center gap-2 w-full text-left"
        >
          <ChevronDown
            className={cn(
              "w-4 h-4 text-t-muted transition-transform",
              open && "rotate-180"
            )}
          />
          <div className="flex-1 min-w-0">
            <span className="text-xs font-medium text-t-primary uppercase tracking-wider">
              {humanizeField(field)}
            </span>
            <span className="text-xs text-t-muted ml-2">{explanation}</span>
          </div>
          <span className="text-xs text-t-muted tabular-nums">
            {items.length} item{items.length !== 1 ? "s" : ""}
          </span>
        </button>
        {open && (
          <div className="space-y-2 mt-3">
            {items.map((item) => (
              <GuardrailSentence
                key={item.id}
                text={item.text}
                status={item.guardrail_status}
                reasons={item.guardrail_reasons}
                citations={item.citations}
                included={item.included}
                onSealClick={onSealClick}
              />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
