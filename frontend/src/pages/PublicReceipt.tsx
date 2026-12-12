import { useParams } from "react-router-dom";
import { useQuery, useMutation } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { money, minutes as fmtMinutes, shortHash } from "../lib/format";
import {
  Shield,
  ShieldCheck,
  ShieldAlert,
  MessageSquare,
  ExternalLink,
  CheckCircle,
  Printer,
} from "lucide-react";
import { useState } from "react";

interface ReceiptData {
  id: string;
  tenant_id: string;
  buyer_name: string;
  period_start: string;
  period_end: string;
  minutes: number;
  amount_cents: number;
  seal_count: number;
  period_root: string;
  breakdown: Record<string, { minutes: number; seal_count: number }>;
  summary: { sentences: { text: string }[] } | null;
  stamped: boolean;
  hosted_invoice_url: string | null;
  status: string;
}

interface VerifyResult {
  receipt_id: string;
  period_root: string;
  computed_root: string;
  seal_count: number;
  matches: boolean;
  stamped: boolean;
}

interface AskResult {
  output: {
    sentences: {
      text: string;
      claim_type: string;
      seal_ids: string[];
      stripe_refs: string[];
    }[];
  };
  guardrail: {
    sentences: { status: string; reasons: string[] }[];
    overall: string;
  };
}

export default function PublicReceipt() {
  const { receiptId = "" } = useParams();
  const [question, setQuestion] = useState("");

  const { data: receipt, isLoading } = useQuery<ReceiptData>({
    queryKey: ["receipt", receiptId],
    queryFn: () => apiFetch(`/api/r/${receiptId}`),
  });

  const verify = useMutation({
    mutationFn: () =>
      apiFetch<VerifyResult>(`/api/r/${receiptId}/verify`, {
        method: "POST",
      }),
  });

  const ask = useMutation({
    mutationFn: (q: string) =>
      apiFetch<AskResult>(`/api/r/${receiptId}/ask`, {
        method: "POST",
        body: JSON.stringify({ question: q }),
      }),
  });

  if (isLoading || !receipt) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="animate-pulse h-64 w-96 bg-gray-200 rounded-2xl" />
      </div>
    );
  }

  const maxMinutes = Math.max(
    ...Object.values(receipt.breakdown || {}).map((d) => d.minutes),
    1
  );

  return (
    <div className="min-h-screen bg-gradient-to-b from-gray-50 to-white print:bg-white">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 px-6 py-4 print:border-b-2 print:border-gray-300">
        <div className="max-w-2xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-teal to-emerald-500 flex items-center justify-center">
              <Shield className="w-4 h-4 text-white" />
            </div>
            <div>
              <span className="font-semibold text-gray-900">ProofOfUse</span>
              <span className="text-gray-400 text-sm ml-2">
                Verified Receipt
              </span>
            </div>
          </div>
          <div className="flex items-center gap-3 print:hidden">
            <button
              onClick={() => window.print()}
              className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-700 transition-colors"
            >
              <Printer className="w-4 h-4" /> Print
            </button>
            {receipt.hosted_invoice_url && (
              <a
                href={receipt.hosted_invoice_url}
                target="_blank"
                rel="noreferrer"
                className="flex items-center gap-1.5 text-sm text-teal hover:text-teal/80 font-medium transition-colors"
              >
                View Stripe invoice{" "}
                <ExternalLink className="w-3.5 h-3.5" />
              </a>
            )}
          </div>
        </div>
      </header>

      <div className="max-w-2xl mx-auto p-6 space-y-6">
        {/* Receipt card */}
        <div className="bg-white rounded-2xl border border-gray-200/60 p-6 shadow-sm print:shadow-none print:border-gray-300">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-xl font-semibold text-gray-900">
                {receipt.buyer_name}
              </h1>
              <div className="text-sm text-gray-500 mt-0.5">
                {new Date(receipt.period_start).toLocaleDateString()} –{" "}
                {new Date(receipt.period_end).toLocaleDateString()}
              </div>
            </div>
            <div className="text-right">
              <div className="text-3xl font-bold text-gray-900 tabular-nums">
                {money(receipt.amount_cents)}
              </div>
              <div className="text-sm text-gray-500 tabular-nums">
                {fmtMinutes(receipt.minutes)}
              </div>
            </div>
          </div>

          {/* Breakdown with mini bars */}
          {receipt.breakdown &&
            Object.keys(receipt.breakdown).length > 0 && (
              <div className="border-t border-gray-100 pt-5 mt-2">
                <div className="text-xs text-gray-500 font-medium uppercase tracking-wider mb-3">
                  Usage breakdown
                </div>
                <div className="space-y-3">
                  {Object.entries(receipt.breakdown).map(
                    ([projectName, data]) => (
                      <div key={projectName}>
                        <div className="flex items-center justify-between text-sm mb-1">
                          <span className="text-gray-700 font-medium">
                            {projectName}
                          </span>
                          <span className="text-gray-500 tabular-nums">
                            {fmtMinutes(data.minutes)} · {data.seal_count}{" "}
                            seals
                          </span>
                        </div>
                        <div className="w-full bg-gray-100 rounded-full h-2 overflow-hidden">
                          <div
                            className="h-full bg-gradient-to-r from-teal to-emerald-400 rounded-full transition-all duration-500"
                            style={{
                              width: `${(data.minutes / maxMinutes) * 100}%`,
                            }}
                          />
                        </div>
                      </div>
                    )
                  )}
                </div>
              </div>
            )}

          {/* Merkle root + seal badge */}
          <div className="border-t border-gray-100 pt-4 mt-5 flex items-center justify-between">
            <div>
              <div className="text-xs text-gray-500 font-medium">
                Seal root
              </div>
              <div className="font-mono text-xs text-gray-600 mt-0.5">
                {shortHash(receipt.period_root)}
              </div>
            </div>
            <div className="flex items-center gap-2">
              {receipt.stamped && (
                <span className="inline-flex items-center gap-1 text-xs font-medium bg-emerald-50 text-emerald-700 px-2.5 py-1 rounded-full border border-emerald-200/50">
                  <CheckCircle className="w-3 h-3" />
                  Stamped on Stripe
                </span>
              )}
              <span className="text-xs text-gray-400 tabular-nums">
                {receipt.seal_count} seals
              </span>
            </div>
          </div>
        </div>

        {/* Verify button */}
        <div className="flex items-center gap-3 print:hidden">
          <button
            onClick={() => verify.mutate()}
            disabled={verify.isPending}
            className="flex items-center gap-2 bg-gradient-to-r from-teal to-emerald-500 text-white px-6 py-2.5 rounded-xl text-sm font-medium hover:shadow-md hover:shadow-teal/20 disabled:opacity-50 transition-all"
          >
            <Shield className="w-4 h-4" />
            {verify.isPending ? "Verifying…" : "Verify receipt"}
          </button>
          {verify.data && (
            <div
              className={`flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium ${
                verify.data.matches
                  ? "bg-emerald-50 text-emerald-700 border border-emerald-200/50"
                  : "bg-red-50 text-red-700 border border-red-200/50"
              }`}
            >
              {verify.data.matches ? (
                <>
                  <ShieldCheck className="w-4 h-4" />
                  Verified — {verify.data.seal_count} seals match the merkle
                  root
                </>
              ) : (
                <>
                  <ShieldAlert className="w-4 h-4" />
                  Mismatch — computed root differs from stamped root
                </>
              )}
            </div>
          )}
        </div>

        {/* AI Summary */}
        {receipt.summary?.sentences && (
          <div className="bg-white rounded-2xl border border-gray-200/60 p-6 shadow-sm print:shadow-none">
            <div className="text-xs text-gray-500 font-medium uppercase tracking-wider mb-3">
              AI Summary
            </div>
            <div className="space-y-2">
              {receipt.summary.sentences.map((s, i) => (
                <p key={i} className="text-sm text-gray-700 leading-relaxed">
                  {s.text}
                </p>
              ))}
            </div>
          </div>
        )}

        {/* Ask your bill */}
        <div className="bg-white rounded-2xl border border-gray-200/60 p-6 shadow-sm print:hidden">
          <h3 className="text-sm font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <MessageSquare className="w-4 h-4 text-teal" /> Ask about this
            bill
          </h3>
          <div className="flex gap-2">
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && question.trim()) {
                  ask.mutate(question);
                }
              }}
              placeholder="Why was I charged for the support-assist project?"
              className="flex-1 border border-gray-200 rounded-xl px-4 py-2.5 text-sm text-gray-700 placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-teal/30 focus:border-teal transition-colors"
            />
            <button
              onClick={() => question.trim() && ask.mutate(question)}
              disabled={ask.isPending || !question.trim()}
              className="bg-gradient-to-r from-teal to-emerald-500 text-white px-5 py-2.5 rounded-xl text-sm font-medium disabled:opacity-50 hover:shadow-md hover:shadow-teal/20 transition-all"
            >
              {ask.isPending ? "…" : "Ask"}
            </button>
          </div>
          {ask.data && (
            <div className="mt-4 space-y-2 pt-4 border-t border-gray-100">
              {ask.data.output?.sentences?.map((s, i) => {
                const g = ask.data.guardrail?.sentences?.[i];
                const status = g?.status || "green";
                return (
                  <div
                    key={i}
                    className={`flex items-start gap-2 text-sm py-1.5 ${
                      status === "red"
                        ? "line-through text-gray-400"
                        : "text-gray-700"
                    }`}
                  >
                    <span
                      className={`mt-0.5 w-4 h-4 rounded-full flex items-center justify-center shrink-0 text-[10px] font-bold ${
                        status === "green"
                          ? "bg-emerald-100 text-emerald-700"
                          : status === "amber"
                            ? "bg-amber-100 text-amber-700"
                            : "bg-red-100 text-red-700"
                      }`}
                    >
                      {status === "green"
                        ? "✓"
                        : status === "amber"
                          ? "!"
                          : "✕"}
                    </span>
                    <span className="leading-relaxed">{s.text}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Verified seal badge */}
        <div className="flex items-center justify-center gap-2 py-6 print:py-10">
          <div className="flex items-center gap-2 px-4 py-2 rounded-full border border-gray-200 bg-white shadow-sm">
            <div className="w-5 h-5 rounded-full bg-gradient-to-br from-teal to-emerald-500 flex items-center justify-center">
              <Shield className="w-3 h-3 text-white" />
            </div>
            <span className="text-xs text-gray-500">Verified by</span>
            <span className="text-xs font-semibold text-teal">ProofOfUse</span>
            <span className="text-xs text-gray-400">·</span>
            <span className="text-xs text-gray-400">
              Tamper-evident usage receipts
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}
