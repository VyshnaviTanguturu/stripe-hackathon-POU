import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import { money, shortDate } from "../../lib/format";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { MonoId } from "@/components/shared/MonoId";
import { EmptyState } from "@/components/shared/EmptyState";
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
import { ShieldAlert, ChevronRight } from "lucide-react";

interface DisputeRow {
  id: string;
  amount_cents: number;
  reason: string;
  stripe_status: string;
  due_by: string | null;
  outcome: string | null;
  created_at: string;
}

export default function DisputesTab() {
  const { tenantId = "agentnow", buyerId = "" } = useParams();
  const navigate = useNavigate();

  const { data: disputes = [], isLoading } = useQuery<DisputeRow[]>({
    queryKey: ["disputes", buyerId],
    queryFn: () => apiFetch(`/api/buyers/${buyerId}/disputes`),
    refetchInterval: 5000,
  });

  if (isLoading) {
    return (
      <div className="space-y-3">
        {Array.from({ length: 3 }).map((_, i) => (
          <Skeleton key={i} className="h-14" />
        ))}
      </div>
    );
  }

  if (disputes.length === 0) {
    return (
      <EmptyState
        icon={ShieldAlert}
        title="No disputes"
        description="When Stripe sends charge.dispute.created, the case opens here automatically."
      />
    );
  }

  return (
    <Card className="overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow className="border-b border-dark-border">
            <TableHead>Dispute</TableHead>
            <TableHead className="text-right">Amount</TableHead>
            <TableHead>Reason</TableHead>
            <TableHead>Status</TableHead>
            <TableHead>Due</TableHead>
            <TableHead>Outcome</TableHead>
            <TableHead className="w-8"></TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {disputes.map((d) => (
            <TableRow
              key={d.id}
              onClick={() => navigate(`/m/${tenantId}/d/${d.id}`)}
              className="cursor-pointer"
            >
              <TableCell>
                <MonoId id={d.id} truncate={16} />
              </TableCell>
              <TableCell className="text-right tabular-nums font-semibold text-t-primary">
                {money(d.amount_cents)}
              </TableCell>
              <TableCell className="text-sm text-t-secondary">
                {d.reason}
              </TableCell>
              <TableCell>
                <StatusBadge status={d.stripe_status} />
              </TableCell>
              <TableCell className="text-xs text-t-muted whitespace-nowrap tabular-nums">
                {d.due_by ? shortDate(d.due_by) : "—"}
              </TableCell>
              <TableCell>
                {d.outcome ? (
                  <Badge variant={d.outcome === "won" ? "success" : "danger"}>
                    {d.outcome}
                  </Badge>
                ) : (
                  <span className="text-t-muted">—</span>
                )}
              </TableCell>
              <TableCell>
                <ChevronRight className="w-4 h-4 text-t-muted" />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
