import { useParams } from "react-router-dom";
import { useQuery, useMutation } from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import { tokens as fmtTokens } from "../../lib/format";
import {
  Shield,
  ShieldCheck,
  RefreshCw,
  CheckCircle,
  XCircle,
  Link as LinkIcon,
} from "lucide-react";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { KpiCard } from "@/components/shared/KpiCard";
import { HashDisplay } from "@/components/shared/HashDisplay";
import { MonoId } from "@/components/shared/MonoId";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { EmptyState } from "@/components/shared/EmptyState";
import { SealBlock } from "@/components/shared/SealBlock";
import { SlideIn } from "@/components/motion/SlideIn";

interface UsageData {
  seal_count: number;
  total_tokens: number;
  by_project: { project: string; tokens: number }[];
  seals: {
    seal_id: string;
    seq: number;
    job_id: string;
    tokens: number;
    completed_at: string;
    project: string;
    seal_hash: string;
    notary_sig: string;
    batch_id: string | null;
  }[];
  forwards: {
    identifier: string;
    value: number;
    seal_count: number;
    sent_at: string | null;
    status: string;
    adjustment_status: string;
    source: string;
    blocked_reason: string | null;
  }[];
}

interface VerifyResult {
  ok: boolean;
  checked: number;
  total_seals: number;
  first_break?: {
    seq: number;
    seal_id: string;
  };
  local_mismatches: {
    seal_id: string;
    seq: number;
    diffs: Record<string, { local: string; notary: string }>;
  }[];
}

export default function UsageTab() {
  const { buyerId = "" } = useParams();
  const { data, isLoading } = useQuery<UsageData>({
    queryKey: ["usage", buyerId],
    queryFn: () => apiFetch(`/api/buyers/${buyerId}/usage`),
    refetchInterval: 2000,
  });

  const verify = useMutation({
    mutationFn: () =>
      apiFetch<VerifyResult>(`/api/buyers/${buyerId}/verify-chain`, {
        method: "POST",
      }),
  });

  if (isLoading || !data) {
    return (
      <div className="space-y-4">
        <div className="grid grid-cols-3 gap-4">
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
          <Skeleton className="h-24" />
        </div>
        <Skeleton className="h-48" />
        <Skeleton className="h-64" />
      </div>
    );
  }

  const maxProjectTokens = Math.max(
    ...data.by_project.map((p) => p.tokens),
    1
  );

  return (
    <div className="space-y-6">
      {/* KPI tiles */}
      <div className="grid grid-cols-3 gap-4">
        <KpiCard
          label="Sealed this period"
          value={data.total_tokens}
          format={fmtTokens}
        />
        <KpiCard
          label="Runs"
          value={data.seal_count}
          format={(n) => n.toLocaleString()}
        />
        <KpiCard
          label="Chain"
          value={data.seal_count}
          format={(n) => `${n.toLocaleString()} seals`}
        />
      </div>

      {/* By-project bars */}
      <Card>
        <CardHeader>
          <CardTitle>By project</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            {data.by_project.map((p) => (
              <div key={p.project} className="flex items-center gap-3">
                <span className="w-28 text-xs text-t-secondary truncate">
                  {p.project}
                </span>
                <div className="flex-1 bg-dark-surface rounded-full h-5 overflow-hidden">
                  <div
                    className="h-full bg-mint/80 rounded-full transition-all duration-500"
                    style={{
                      width: `${(p.tokens / maxProjectTokens) * 100}%`,
                    }}
                  />
                </div>
                <span className="text-xs text-t-muted tabular-nums w-20 text-right">
                  {fmtTokens(p.tokens)}
                </span>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Seal chain visualization */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Seal chain</CardTitle>
          <div className="flex items-center gap-3">
            {verify.data && (
              <Badge
                variant={
                  verify.data.ok && verify.data.local_mismatches.length === 0
                    ? "success"
                    : "danger"
                }
              >
                {verify.data.ok && verify.data.local_mismatches.length === 0
                  ? `${verify.data.total_seals} seals verified`
                  : "Chain broken"}
              </Badge>
            )}
            <Button
              size="sm"
              variant="secondary"
              onClick={() => verify.mutate()}
              disabled={verify.isPending}
            >
              <RefreshCw
                className={`w-3.5 h-3.5 ${verify.isPending ? "animate-spin" : ""}`}
              />
              Verify chain
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          {/* Chain visualization */}
          <div className="flex items-center gap-2 overflow-x-auto pb-2 mb-4">
            {data.seals.slice(0, 8).map((s, i) => (
              <div key={s.seal_id} className="flex items-center gap-2">
                <SealBlock
                  sealId={s.seal_id}
                  hash={s.seal_hash}
                  seq={s.seq}
                  tokens={s.tokens}
                  project={s.project}
                  isNew={i === 0}
                  isTampered={
                    verify.data?.local_mismatches?.some(
                      (m) => m.seal_id === s.seal_id
                    ) ?? false
                  }
                />
                {i < Math.min(data.seals.length - 1, 7) && (
                  <LinkIcon className="w-3 h-3 text-t-muted shrink-0" />
                )}
              </div>
            ))}
            {data.seals.length > 8 && (
              <span className="text-xs text-t-muted whitespace-nowrap">
                +{data.seals.length - 8} more
              </span>
            )}
          </div>

          {/* Verify result detail */}
          {verify.data && (
            <SlideIn direction="up">
              <div
                className={`rounded-lg px-4 py-3 text-sm ${
                  verify.data.ok && verify.data.local_mismatches.length === 0
                    ? "bg-mint/10 border border-mint/20"
                    : "bg-danger/10 border border-danger/20"
                }`}
              >
                {verify.data.ok &&
                verify.data.local_mismatches.length === 0 ? (
                  <div className="flex items-center gap-2 text-mint">
                    <CheckCircle className="w-4 h-4" />
                    All {verify.data.total_seals} seals match the notary copy
                  </div>
                ) : verify.data.local_mismatches.length > 0 ? (
                  <div className="flex items-start gap-2 text-danger">
                    <XCircle className="w-4 h-4 mt-0.5 shrink-0" />
                    <div>
                      <p className="font-medium">Tamper detected</p>
                      <p className="text-t-secondary mt-1">
                        {verify.data.local_mismatches[0].seal_id} — AgentNow
                        says{" "}
                        {Object.entries(
                          verify.data.local_mismatches[0].diffs
                        )
                          .map(([k, v]) => `${k}: ${v.local}`)
                          .join(", ")}
                        , notary says{" "}
                        {Object.entries(
                          verify.data.local_mismatches[0].diffs
                        )
                          .map(([k, v]) => `${k}: ${v.notary}`)
                          .join(", ")}
                      </p>
                    </div>
                  </div>
                ) : (
                  <div className="flex items-center gap-2 text-danger">
                    <XCircle className="w-4 h-4" />
                    Chain broken at seal #{verify.data.first_break?.seq}
                  </div>
                )}
              </div>
            </SlideIn>
          )}
        </CardContent>
      </Card>

      {/* Seals table */}
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Seals (newest first)</CardTitle>
          <div className="flex items-center gap-1.5 text-xs text-mint">
            <span className="w-1.5 h-1.5 rounded-full bg-mint animate-pulse" />
            Live
          </div>
        </CardHeader>
        <CardContent className="px-0 pb-0">
          {data.seals.length === 0 ? (
            <EmptyState
              icon={Shield}
              title="No seals yet"
              description="Sealed usage events will appear here"
              className="py-8"
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Seal</TableHead>
                  <TableHead>Completed</TableHead>
                  <TableHead className="text-right">Tokens</TableHead>
                  <TableHead>Project</TableHead>
                  <TableHead>Hash</TableHead>
                  <TableHead>Notary</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.seals.map((s) => (
                  <TableRow key={s.seal_id}>
                    <TableCell>
                      <MonoId id={s.seal_id} truncate={16} />
                    </TableCell>
                    <TableCell className="text-t-secondary text-xs">
                      {new Date(s.completed_at).toLocaleString()}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {Math.round(s.tokens * 1000).toLocaleString()}
                    </TableCell>
                    <TableCell className="text-t-secondary">
                      {s.project}
                    </TableCell>
                    <TableCell>
                      <HashDisplay hash={s.seal_hash} />
                    </TableCell>
                    <TableCell>
                      <ShieldCheck className="w-4 h-4 text-mint" />
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>

      {/* Forwards table */}
      <Card>
        <CardHeader>
          <CardTitle>
            Meter forwards{" "}
            <span className="font-normal text-t-muted">
              (what ProofOfUse sent to Stripe)
            </span>
          </CardTitle>
        </CardHeader>
        <CardContent className="px-0 pb-0">
          {data.forwards.length === 0 ? (
            <EmptyState
              icon={Shield}
              title="No forwards yet"
              description="Meter event forwards will appear here"
              className="py-8"
            />
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Identifier</TableHead>
                  <TableHead className="text-right">Value</TableHead>
                  <TableHead className="text-right">Seals</TableHead>
                  <TableHead>Sent</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead>Adjustment</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.forwards.map((f) => (
                  <TableRow
                    key={f.identifier}
                    className={
                      f.source === "retry_bug"
                        ? "bg-danger/5"
                        : f.status === "blocked"
                          ? "bg-warning/5"
                          : ""
                    }
                  >
                    <TableCell>
                      <MonoId id={f.identifier} truncate={24} />
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {fmtTokens(f.value)}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {f.seal_count}
                    </TableCell>
                    <TableCell className="text-t-secondary text-xs">
                      {f.sent_at
                        ? new Date(f.sent_at).toLocaleTimeString()
                        : "—"}
                    </TableCell>
                    <TableCell>
                      <StatusBadge status={f.status} />
                    </TableCell>
                    <TableCell className="text-t-secondary">
                      {f.adjustment_status !== "none"
                        ? f.adjustment_status
                        : "—"}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
