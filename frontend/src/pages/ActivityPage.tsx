import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { shortDate } from "../lib/format";
import { PageHeader } from "@/components/shared/PageHeader";
import { Card } from "@/components/ui/card";
import { StatusBadge } from "@/components/shared/StatusBadge";
import { MonoId } from "@/components/shared/MonoId";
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
import {
  Lock,
  ArrowRight,
  Zap,
  FileText,
  Receipt,
  Stamp,
  AlertTriangle,
  Bell,
  Check,
  X,
  Ban,
  Clock,
  Activity,
} from "lucide-react";
import { cn } from "@/lib/cn";

interface ActivityRow {
  id: number;
  tenant_id: string | null;
  buyer_id: string | null;
  kind: string;
  level: string;
  message: string;
  ref: string | null;
  created_at: string;
}

const KIND_ICONS: Record<string, typeof Lock> = {
  seal: Lock,
  forward: ArrowRight,
  webhook: Zap,
  invoice: FileText,
  receipt: Receipt,
  stamp: Stamp,
  dispute: AlertTriangle,
  alert: Bell,
  approve: Check,
  reject: X,
  blocked: Ban,
  clock: Clock,
};

const LEVEL_BG: Record<string, string> = {
  info: "bg-dark-surface text-t-muted",
  success: "bg-mint/10 text-mint",
  warning: "bg-warning/10 text-warning",
  error: "bg-danger/10 text-danger",
};

export default function ActivityPage() {
  const { data: rows = [], isLoading } = useQuery<ActivityRow[]>({
    queryKey: ["activity"],
    queryFn: () => apiFetch("/api/activity?limit=100"),
    refetchInterval: 3000,
  });

  return (
    <div>
      <PageHeader
        title="Activity"
        subtitle="Real-time event stream from ProofOfUse notary and Stripe webhooks"
      />

      <Card className="overflow-hidden">
        <Table>
          <TableHeader>
            <TableRow className="border-b border-dark-border">
              <TableHead className="w-10"></TableHead>
              <TableHead>Event</TableHead>
              <TableHead>Message</TableHead>
              <TableHead>Ref</TableHead>
              <TableHead className="text-right">Time</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading &&
              Array.from({ length: 8 }).map((_, i) => (
                <TableRow key={i}>
                  <TableCell><Skeleton className="h-6 w-6 rounded-full" /></TableCell>
                  <TableCell><Skeleton className="h-5 w-16" /></TableCell>
                  <TableCell><Skeleton className="h-4 w-48" /></TableCell>
                  <TableCell><Skeleton className="h-4 w-24" /></TableCell>
                  <TableCell><Skeleton className="h-4 w-28 ml-auto" /></TableCell>
                </TableRow>
              ))}
            {rows.map((r) => {
              const Icon = KIND_ICONS[r.kind] || Activity;
              return (
                <TableRow key={r.id} className="animate-fade-in">
                  <TableCell>
                    <div
                      className={cn(
                        "w-7 h-7 rounded-full flex items-center justify-center",
                        LEVEL_BG[r.level] || LEVEL_BG.info
                      )}
                    >
                      <Icon className="w-3.5 h-3.5" />
                    </div>
                  </TableCell>
                  <TableCell>
                    <StatusBadge status={r.level} />
                    <span className="ml-1.5 text-xs text-t-muted">{r.kind}</span>
                  </TableCell>
                  <TableCell className="max-w-md truncate text-sm text-t-secondary">
                    {r.message}
                  </TableCell>
                  <TableCell>
                    {r.ref ? (
                      <MonoId id={r.ref} truncate={20} />
                    ) : (
                      <span className="text-t-muted">—</span>
                    )}
                  </TableCell>
                  <TableCell className="text-right text-xs text-t-muted whitespace-nowrap tabular-nums">
                    {shortDate(r.created_at)}
                  </TableCell>
                </TableRow>
              );
            })}
            {!isLoading && rows.length === 0 && (
              <TableRow>
                <TableCell colSpan={5}>
                  <EmptyState
                    icon={Activity}
                    title="No activity yet"
                    description="Events will appear here as the system processes seals, forwards, and webhooks."
                  />
                </TableCell>
              </TableRow>
            )}
          </TableBody>
        </Table>
      </Card>
    </div>
  );
}
