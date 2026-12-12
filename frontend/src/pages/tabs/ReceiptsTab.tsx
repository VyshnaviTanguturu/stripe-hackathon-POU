import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../../api/client";
import { money, minutes as fmtMinutes } from "../../lib/format";
import { Card } from "@/components/ui/card";
import { HashDisplay } from "@/components/shared/HashDisplay";
import { MonoId } from "@/components/shared/MonoId";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { EmptyState } from "@/components/shared/EmptyState";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableHeader,
  TableHead,
  TableBody,
  TableRow,
  TableCell,
} from "@/components/ui/table";
import { ShieldCheck, Calendar, ExternalLink } from "lucide-react";

export default function ReceiptsTab() {
  const { buyerId = "" } = useParams();

  const { data: receipts = [], isLoading } = useQuery<any[]>({
    queryKey: ["receipts", buyerId],
    queryFn: () => apiFetch(`/api/buyers/${buyerId}/receipts`),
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

  if (receipts.length === 0) {
    return (
      <EmptyState
        icon={Calendar}
        title="No receipts yet"
        description="A receipt is created when Stripe drafts the invoice (invoice.created). Advance the test clock to the end of the period."
      />
    );
  }

  return (
    <Card className="overflow-hidden">
      <Table>
        <TableHeader>
          <TableRow className="border-b border-dark-border">
            <TableHead>Receipt</TableHead>
            <TableHead>Period</TableHead>
            <TableHead className="text-right">Minutes</TableHead>
            <TableHead className="text-right">Amount</TableHead>
            <TableHead>Seal root</TableHead>
            <TableHead>Stamped</TableHead>
            <TableHead>Status</TableHead>
            <TableHead className="w-8"></TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {receipts.map((r: any) => (
            <TableRow key={r.id}>
              <TableCell>
                <MonoId id={r.id} truncate={16} />
              </TableCell>
              <TableCell className="text-xs text-t-secondary whitespace-nowrap">
                {r.period_start} – {r.period_end}
              </TableCell>
              <TableCell className="text-right tabular-nums text-t-primary">
                {fmtMinutes(r.minutes)}
              </TableCell>
              <TableCell className="text-right tabular-nums font-semibold text-t-primary">
                {money(r.amount_cents)}
              </TableCell>
              <TableCell>
                <HashDisplay hash={r.period_root} />
              </TableCell>
              <TableCell>
                {r.stamped ? (
                  <ShieldCheck className="w-4 h-4 text-mint" />
                ) : (
                  <span className="text-t-muted">—</span>
                )}
              </TableCell>
              <TableCell>
                <StatusBadge status={r.status} />
              </TableCell>
              <TableCell>
                <a
                  href={`/r/${r.id}`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-t-muted hover:text-mint transition-colors"
                >
                  <ExternalLink className="w-3.5 h-3.5" />
                </a>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
