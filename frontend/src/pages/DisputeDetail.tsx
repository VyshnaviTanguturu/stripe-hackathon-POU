import { useParams, NavLink } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { money, shortDate } from "../lib/format";
import {
  ArrowLeft,
  Shield,
  AlertTriangle,
  Send,
  Sparkles,
  PackageCheck,
} from "lucide-react";
import { useState } from "react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { GuardrailSentence } from "@/components/shared/GuardrailSentence";
import { ProgressRing } from "@/components/motion/ProgressRing";
import { TypeWriter } from "@/components/motion/TypeWriter";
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
}

export default function DisputeDetail() {
  const { tenantId = "voicenow", disputeId = "" } = useParams();
  const qc = useQueryClient();
  const [newText, setNewText] = useState("");
  const [newField, setNewField] = useState("uncategorized_text");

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

  const addSentence = useMutation({
    mutationFn: () =>
      apiFetch(`/api/disputes/${disputeId}/evidence`, {
        method: "POST",
        body: JSON.stringify({
          stripe_field: newField,
          text: newText,
          claim_type: "fact",
          seal_ids: [],
          stripe_refs: [],
        }),
      }),
    onSuccess: () => {
      setNewText("");
      qc.invalidateQueries({ queryKey: ["dispute"] });
    },
  });

  const stage = useMutation({
    mutationFn: () =>
      apiFetch(`/api/disputes/${disputeId}/stage`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dispute"] }),
  });

  const submit = useMutation({
    mutationFn: () =>
      apiFetch(`/api/disputes/${disputeId}/submit`, { method: "POST" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["dispute"] }),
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

  const grouped: Record<string, EvidenceItem[]> = {};
  for (const item of dispute.evidence_items) {
    if (!grouped[item.stripe_field]) grouped[item.stripe_field] = [];
    grouped[item.stripe_field].push(item);
  }

  const evidenceCount = dispute.evidence_items.length;
  const submissionProgress = dispute.submitted_at
    ? 100
    : dispute.staged_at
      ? 75
      : evidenceCount > 0
        ? 40
        : 0;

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
            <span>{dispute.reason}</span>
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

      {/* Evidence items */}
      <div className="space-y-4">
        {Object.entries(grouped).map(([field, items]) => (
          <Card key={field}>
            <CardContent className="pt-5">
              <p className="text-xs font-medium text-t-muted uppercase tracking-wider mb-3">
                {field.replace(/_/g, " ")}
              </p>
              <TypeWriter
                className="space-y-2"
                items={items.map((item) => (
                  <GuardrailSentence
                    key={item.id}
                    text={item.text}
                    status={item.guardrail_status}
                    reasons={item.guardrail_reasons}
                    citations={item.citations}
                    included={item.included}
                  />
                ))}
              />
            </CardContent>
          </Card>
        ))}
      </div>

      {/* Add sentence */}
      {dispute.stripe_status.includes("needs_response") && (
        <Card className="mt-4">
          <CardContent className="pt-5">
            <p className="text-xs font-medium text-t-muted uppercase tracking-wider mb-3">
              Add evidence sentence
            </p>
            <div className="flex gap-2">
              <Select
                value={newField}
                onChange={(e) => setNewField(e.target.value)}
                className="w-44"
              >
                <option value="uncategorized_text">Uncategorized</option>
                <option value="product_description">
                  Product description
                </option>
                <option value="customer_name">Customer name</option>
                <option value="customer_email_address">Customer email</option>
                <option value="service_documentation">Service docs</option>
              </Select>
              <Input
                value={newText}
                onChange={(e) => setNewText(e.target.value)}
                placeholder="Type evidence sentence..."
                className="flex-1"
              />
              <Button
                size="default"
                onClick={() => addSentence.mutate()}
                disabled={addSentence.isPending || !newText.trim()}
              >
                Add
              </Button>
            </div>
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
            ? "Generating…"
            : "Generate AI evidence"}
        </Button>
        <Button
          variant="secondary"
          onClick={() => stage.mutate()}
          disabled={stage.isPending || dispute.evidence_items.length === 0}
        >
          <PackageCheck className="w-4 h-4" />
          {stage.isPending ? "Staging…" : "Stage evidence"}
        </Button>
        <Button
          variant="primary"
          onClick={() => submit.mutate()}
          disabled={submit.isPending || !dispute.staged_at}
        >
          <Send className="w-4 h-4" />
          {submit.isPending ? "Submitting…" : "Submit to Stripe"}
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
    </div>
  );
}
