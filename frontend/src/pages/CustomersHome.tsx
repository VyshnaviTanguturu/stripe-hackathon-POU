import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { useParams, useNavigate } from "react-router-dom";
import { apiFetch } from "../api/client";
import { money, minutes as fmtMinutes } from "../lib/format";
import { RefreshCw, Users, AlertTriangle, ChevronRight, Clock } from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";
import { KpiCard } from "@/components/shared/KpiCard";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { EmptyState } from "@/components/shared/EmptyState";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "@/components/ui/table";
import { cn } from "@/lib/cn";

interface Merchant {
  id: string;
  name: string;
  tagline: string;
  data_source: string;
  mode: string;
  sample_stats: Record<string, number> | null;
  sealed_count: number;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  stripe_schedule_id: string | null;
  credit_grant_id: string | null;
}

interface BuyerRow {
  id: string;
  external_ref: string;
  name: string;
  country: string;
  price_label: string;
  sealed_minutes: number;
  stripe_minutes: number | null;
  preview_total_cents: number | null;
  status: string;
  risk_score: number;
  test_clock_id: string | null;
  is_sample: boolean;
  open_disputes: number;
  open_findings: number;
}

interface BuyersResponse {
  buyers: BuyerRow[];
  kpis: {
    buyer_count: number;
    sealed_minutes: number;
    at_risk_cents: number;
    open_findings: number;
    open_disputes: number;
  };
}

export default function CustomersHome() {
  const { tenantId = "voicenow" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();

  const { data: merchants = [] } = useQuery<Merchant[]>({
    queryKey: ["merchants"],
    queryFn: () => apiFetch("/api/merchants"),
  });

  const { data, isLoading, error } = useQuery<BuyersResponse>({
    queryKey: ["buyers", tenantId],
    queryFn: () => apiFetch(`/api/merchants/${tenantId}/buyers`),
    refetchInterval: 10000,
  });

  const reconcileAll = useMutation({
    mutationFn: async () => {
      const livebuyers = (data?.buyers || []).filter((b) => !b.is_sample);
      for (const b of livebuyers) {
        await apiFetch(`/api/buyers/${b.id}/reconcile`, { method: "POST" });
      }
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ["buyers"] }),
  });

  const kpis = data?.kpis;
  const buyers = data?.buyers || [];

  return (
    <div>
      <PageHeader
        title="Customers"
        subtitle="Overview of all buyers and billing health across merchants"
      />

      {/* Merchant cards */}
      <div className="mb-6">
        <p className="text-xs text-t-muted font-medium mb-2 uppercase tracking-wider">Merchants</p>
        <div className="flex gap-3 overflow-x-auto pb-2">
          {merchants.map((m) => (
            <button
              key={m.id}
              onClick={() => navigate(`/m/${m.id}`)}
              className={cn(
                "flex-shrink-0 w-56 rounded-xl border p-4 text-left transition-all",
                m.id === tenantId
                  ? "border-l-2 border-l-mint border-y-dark-border border-r-dark-border bg-dark-raised"
                  : "border-dark-border bg-dark-surface hover:bg-dark-raised"
              )}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="font-semibold text-sm text-t-primary">{m.name}</span>
                {m.data_source === "sample" && (
                  <Badge variant="neutral" className="text-[10px]">Sample</Badge>
                )}
              </div>
              <div className="text-xs text-t-muted">{m.tagline}</div>
              <div className="mt-2 text-xs text-t-muted tabular-nums">
                {m.sealed_count.toLocaleString()} sealed
              </div>
            </button>
          ))}
        </div>
      </div>

      {/* KPI strip */}
      {kpis && (
        <div className="flex gap-3 mb-6">
          <KpiCard label="Buyers" value={kpis.buyer_count} />
          <KpiCard
            label="Sealed this period"
            value={kpis.sealed_minutes}
            format={(n) => fmtMinutes(Math.round(n))}
          />
          <KpiCard
            label="At risk"
            value={kpis.at_risk_cents}
            format={(n) => money(Math.round(n))}
            variant="danger"
          />
          <KpiCard label="Findings" value={kpis.open_findings} />
          <KpiCard label="Disputes" value={kpis.open_disputes} />
          <div className="ml-auto flex items-end">
            <Button
              onClick={() => reconcileAll.mutate()}
              disabled={reconcileAll.isPending}
            >
              <RefreshCw className={cn("w-4 h-4", reconcileAll.isPending && "animate-spin")} />
              Reconcile all
            </Button>
          </div>
        </div>
      )}

      {isLoading && !kpis && (
        <div className="flex gap-3 mb-6">
          {Array.from({ length: 5 }).map((_, i) => (
            <Skeleton key={i} className="h-20 flex-1" />
          ))}
        </div>
      )}

      {/* Buyers table */}
      <Card className="overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow className="border-b border-dark-border">
              <TableHead>Customer</TableHead>
              <TableHead>Price rule</TableHead>
              <TableHead className="text-right">Sealed (POU)</TableHead>
              <TableHead className="text-right">Stripe meter</TableHead>
              <TableHead className="text-right">Invoice preview</TableHead>
              <TableHead>Status</TableHead>
              <TableHead className="text-right">Risk</TableHead>
              <TableHead className="w-8"></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading && (
              <TableRow>
                <TableCell colSpan={8}>
                  <div className="space-y-3 py-4">
                    {Array.from({ length: 4 }).map((_, i) => (
                      <Skeleton key={i} className="h-10" />
                    ))}
                  </div>
                </TableCell>
              </TableRow>
            )}
            {error && (
              <TableRow>
                <TableCell colSpan={8} className="text-center text-danger py-8">
                  Error loading buyers: {(error as Error).message}
                </TableCell>
              </TableRow>
            )}
            {buyers.map((b) => (
              <TableRow
                key={b.id}
                onClick={() => !b.is_sample && navigate(`/m/${tenantId}/c/${b.id}/usage`)}
                className={cn(
                  b.is_sample
                    ? "opacity-40 cursor-not-allowed"
                    : "cursor-pointer",
                  b.risk_score >= 60 && !b.is_sample && "bg-warning/5"
                )}
                title={b.is_sample ? "Sample merchant — not connected to Stripe" : ""}
              >
                <TableCell>
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-full bg-dark-surface flex items-center justify-center text-xs font-semibold text-t-secondary">
                      {b.name.charAt(0)}
                    </div>
                    <div>
                      <div className="font-medium text-t-primary">{b.name}</div>
                      <div className="text-xs text-t-muted flex items-center gap-1">
                        {b.country}
                        {b.test_clock_id && <Clock className="w-3 h-3 text-warning" />}
                      </div>
                    </div>
                  </div>
                </TableCell>
                <TableCell className="text-xs text-t-secondary">{b.price_label}</TableCell>
                <TableCell className="text-right tabular-nums text-t-primary">
                  {fmtMinutes(b.sealed_minutes)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {b.stripe_minutes !== null ? (
                    <span className={b.stripe_minutes !== b.sealed_minutes ? "text-danger font-semibold" : "text-t-primary"}>
                      {fmtMinutes(b.stripe_minutes)}
                      {b.stripe_minutes !== b.sealed_minutes && (
                        <span className="text-xs ml-1 text-danger">
                          (+{fmtMinutes(b.stripe_minutes - b.sealed_minutes)})
                        </span>
                      )}
                    </span>
                  ) : (
                    <span className="text-t-muted">—</span>
                  )}
                </TableCell>
                <TableCell className="text-right tabular-nums font-semibold text-t-primary">
                  {b.preview_total_cents !== null ? money(b.preview_total_cents) : "—"}
                </TableCell>
                <TableCell>
                  <StatusBadge status={b.status} />
                </TableCell>
                <TableCell className="text-right">
                  <span
                    className={cn(
                      "font-semibold tabular-nums",
                      b.risk_score >= 60
                        ? "text-danger"
                        : b.risk_score >= 30
                          ? "text-warning"
                          : "text-t-muted"
                    )}
                  >
                    {b.risk_score}
                    {b.risk_score >= 60 && (
                      <AlertTriangle className="w-3 h-3 inline ml-1" />
                    )}
                  </span>
                </TableCell>
                <TableCell>
                  {!b.is_sample && (
                    <ChevronRight className="w-4 h-4 text-t-muted" />
                  )}
                </TableCell>
              </TableRow>
            ))}
            {!isLoading && buyers.length === 0 && (
              <TableRow>
                <TableCell colSpan={8}>
                  <EmptyState
                    icon={Users}
                    title="No customers yet"
                    description="Run `make seed` or open Stripe setup to create demo data."
                  />
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
        <div className="px-5 py-2.5 text-xs text-t-muted border-t border-dark-border/50">
          Prices, subscriptions, meter totals and previews from Stripe · seals and risk from ProofOfUse
        </div>
      </Card>
    </div>
  );
}
