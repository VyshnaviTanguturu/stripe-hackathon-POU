import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import {
  Clock,
  CreditCard,
  Play,
  RefreshCw,
  Settings,
  CheckCircle,
  XCircle,
  Trash2,
  Sprout,
  Zap,
  RotateCcw,
  Webhook,
  Brain,
} from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { MonoId } from "@/components/shared/MonoId";
import { PageHeader } from "@/components/shared/PageHeader";
import { SlideIn } from "@/components/motion/SlideIn";

interface DemoStatus {
  clock_id: string | null;
  clock_time: string | null;
  clock_status: string | null;
  mode: string;
}

interface SetupStatus {
  settings: Record<string, { value: string | null; ok: boolean }>;
  all_ok: boolean;
}

interface AiCacheStats {
  total: number;
  by_role: Record<string, number>;
}

export default function DemoPanel() {
  const qc = useQueryClient();
  const [months, setMonths] = useState(1);
  const [extraHours, setExtraHours] = useState(2);
  const [confirmReset, setConfirmReset] = useState(false);

  const { data: status } = useQuery<DemoStatus>({
    queryKey: ["demo-status"],
    queryFn: () => apiFetch("/api/demo/status"),
    refetchInterval: 5000,
  });

  const { data: setup } = useQuery<SetupStatus>({
    queryKey: ["setup-status"],
    queryFn: () => apiFetch("/api/demo/setup/status"),
  });

  const { data: aiCache } = useQuery<AiCacheStats>({
    queryKey: ["ai-cache"],
    queryFn: () => apiFetch("/api/demo/ai-cache"),
  });

  const invalidateAll = () => {
    qc.invalidateQueries({ queryKey: ["demo-status"] });
    qc.invalidateQueries({ queryKey: ["buyers"] });
    qc.invalidateQueries({ queryKey: ["merchants"] });
    qc.invalidateQueries({ queryKey: ["ai-cache"] });
  };

  const advanceClock = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/advance-clock", {
        method: "POST",
        body: JSON.stringify({ months, extra_hours: extraHours }),
      }),
    onSuccess: (data: any) => {
      invalidateAll();
      toast.success(`Clock advancing to ${data?.advanced_to ?? "next period"}`);
    },
    onError: (error: Error) => {
      toast.error(`Failed: ${error.message}`);
    },
  });

  const useDisputeCard = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/use-dispute-card", { method: "POST" }),
    onSuccess: () => toast.success("Switched to product-not-received dispute card"),
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  const useFraudDisputeCard = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/use-fraud-dispute-card", { method: "POST" }),
    onSuccess: () => toast.success("Switched to fraud dispute card"),
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  const useNormalCard = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/use-normal-card", { method: "POST" }),
    onSuccess: () => toast.success("Switched to normal card"),
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  const resetDemo = useMutation({
    mutationFn: () => apiFetch("/api/demo/reset", { method: "POST" }),
    onSuccess: () => {
      invalidateAll();
      setConfirmReset(false);
      toast.success("Demo data reset");
    },
    onError: (error: Error) => toast.error(`Reset failed: ${error.message}`),
  });

  const seedMonth1 = useMutation({
    mutationFn: () => apiFetch("/api/demo/seed-month1", { method: "POST" }),
    onSuccess: () => {
      invalidateAll();
      toast.success("Month 1 seeded — 400 agent runs + reconcile");
    },
    onError: (error: Error) => toast.error(`Seed failed: ${error.message}`),
  });

  const liveRuns = useMutation({
    mutationFn: () => apiFetch("/api/demo/live-runs", { method: "POST" }),
    onSuccess: (data: any) => {
      invalidateAll();
      toast.success(`Created ${data?.count ?? 3} live runs`);
    },
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  const retryBug = useMutation({
    mutationFn: () => apiFetch("/api/demo/retry-bug", { method: "POST" }),
    onSuccess: (data: any) => {
      invalidateAll();
      toast.success(`Retry bug: ${data?.status ?? "done"}`);
    },
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  const replayWebhook = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/replay-last-webhook", { method: "POST" }),
    onSuccess: (data: any) => {
      invalidateAll();
      toast.success(`Replayed: ${data?.replayed ?? "webhook"}`);
    },
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  const clearAiCache = useMutation({
    mutationFn: () =>
      apiFetch("/api/demo/ai-cache", { method: "DELETE" }),
    onSuccess: (data: any) => {
      qc.invalidateQueries({ queryKey: ["ai-cache"] });
      toast.success(`Cleared ${data?.deleted ?? 0} AI cache entries`);
    },
    onError: (error: Error) => toast.error(`Failed: ${error.message}`),
  });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Demo Panel"
        subtitle="Control test clock, card type, data seeding, and Stripe setup"
      />

      {/* Status */}
      <SlideIn direction="up">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Settings className="w-4 h-4" /> Current State
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex gap-8 text-sm">
              <div>
                <span className="text-t-muted text-xs uppercase tracking-wider">
                  Test clock
                </span>
                <div className="mt-1">
                  {status?.clock_id ? (
                    <MonoId id={status.clock_id} />
                  ) : (
                    <span className="text-t-muted">Not set</span>
                  )}
                </div>
              </div>
              <div>
                <span className="text-t-muted text-xs uppercase tracking-wider">
                  Clock time
                </span>
                <div className="mt-1 text-t-primary">
                  {status?.clock_time ? (
                    new Date(status.clock_time).toLocaleString()
                  ) : (
                    <span className="text-t-muted">—</span>
                  )}
                </div>
              </div>
              <div>
                <span className="text-t-muted text-xs uppercase tracking-wider">
                  Mode
                </span>
                <div className="mt-1">
                  <Badge
                    variant={
                      status?.mode === "guard" ? "danger" : "success"
                    }
                  >
                    {status?.mode || "—"}
                  </Badge>
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      </SlideIn>

      {/* Data Controls */}
      <SlideIn direction="up" delay={0.05}>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Sprout className="w-4 h-4" /> Data Controls
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex gap-3 flex-wrap">
              {!confirmReset ? (
                <Button
                  variant="destructive"
                  onClick={() => setConfirmReset(true)}
                >
                  <Trash2 className="w-4 h-4" />
                  Reset all data
                </Button>
              ) : (
                <div className="flex items-center gap-2">
                  <span className="text-sm text-danger">Are you sure?</span>
                  <Button
                    variant="destructive"
                    size="sm"
                    onClick={() => resetDemo.mutate()}
                    disabled={resetDemo.isPending}
                  >
                    {resetDemo.isPending ? "Resetting…" : "Yes, reset"}
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    onClick={() => setConfirmReset(false)}
                  >
                    Cancel
                  </Button>
                </div>
              )}

              <Button
                onClick={() => seedMonth1.mutate()}
                disabled={seedMonth1.isPending}
              >
                <Sprout className="w-4 h-4" />
                {seedMonth1.isPending ? "Seeding…" : "Seed Month 1"}
              </Button>

              <Button
                variant="secondary"
                onClick={() => liveRuns.mutate()}
                disabled={liveRuns.isPending}
              >
                <Zap className="w-4 h-4" />
                {liveRuns.isPending ? "Creating…" : "Create 3 live runs"}
              </Button>

              <Button
                variant="secondary"
                onClick={() => retryBug.mutate()}
                disabled={retryBug.isPending}
              >
                <RotateCcw className="w-4 h-4" />
                {retryBug.isPending ? "Firing…" : "Fire retry bug"}
              </Button>

              <Button
                variant="secondary"
                onClick={() => replayWebhook.mutate()}
                disabled={replayWebhook.isPending}
              >
                <Webhook className="w-4 h-4" />
                {replayWebhook.isPending ? "Replaying…" : "Replay last webhook"}
              </Button>
            </div>
            <p className="text-xs text-t-muted">
              Seed Month 1 creates 400 agent runs for Acme and runs reconcile.
              Live runs creates 3 quick agent runs. Retry bug re-sends the latest batch.
            </p>
          </CardContent>
        </Card>
      </SlideIn>

      {/* Clock controls */}
      <SlideIn direction="up" delay={0.1}>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Clock className="w-4 h-4" /> Test Clock
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-4">
              <span className="text-sm text-t-muted">Advance:</span>
              <Input
                type="number"
                value={months}
                onChange={(e) => setMonths(+e.target.value)}
                className="w-16"
                min={1}
                max={3}
              />
              <span className="text-sm text-t-secondary">months +</span>
              <Input
                type="number"
                value={extraHours}
                onChange={(e) => setExtraHours(+e.target.value)}
                className="w-16"
              />
              <span className="text-sm text-t-secondary">hours</span>
              <Button
                onClick={() => advanceClock.mutate()}
                disabled={advanceClock.isPending || status?.clock_status === "advancing"}
              >
                <Play className="w-4 h-4" />
                {advanceClock.isPending || status?.clock_status === "advancing"
                  ? "Waiting for Stripe…"
                  : "Advance clock"}
              </Button>
              {status?.clock_status === "advancing" && (
                <span className="text-xs text-warning">
                  Previous advance is still processing. This usually takes a few seconds.
                </span>
              )}
            </div>
          </CardContent>
        </Card>
      </SlideIn>

      {/* Card controls */}
      <SlideIn direction="up" delay={0.15}>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <CreditCard className="w-4 h-4" /> Payment Card
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex gap-3 flex-wrap">
              <Button
                variant="destructive"
                onClick={() => useDisputeCard.mutate()}
                disabled={useDisputeCard.isPending}
              >
                <CreditCard className="w-4 h-4" />
                {useDisputeCard.isPending ? "Switching..." : "Product not received"}
              </Button>
              <Button
                variant="destructive"
                onClick={() => useFraudDisputeCard.mutate()}
                disabled={useFraudDisputeCard.isPending}
              >
                <CreditCard className="w-4 h-4" />
                {useFraudDisputeCard.isPending ? "Switching..." : "Fraud dispute"}
              </Button>
              <Button
                variant="secondary"
                onClick={() => useNormalCard.mutate()}
                disabled={useNormalCard.isPending}
              >
                {useNormalCard.isPending ? "Switching..." : "Normal card"}
              </Button>
            </div>
            <p className="text-xs text-t-muted">
              Dispute cards trigger automatic disputes on the next invoice payment.
              Sets default payment method on both customer and subscription.
            </p>
          </CardContent>
        </Card>
      </SlideIn>

      {/* AI Cache */}
      <SlideIn direction="up" delay={0.2}>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Brain className="w-4 h-4" /> AI Cache
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex items-center gap-4">
              <span className="text-sm text-t-secondary">
                {aiCache?.total ?? 0} cached entries
              </span>
              {aiCache?.by_role && Object.keys(aiCache.by_role).length > 0 && (
                <div className="flex gap-2">
                  {Object.entries(aiCache.by_role).map(([role, count]) => (
                    <Badge key={role} variant="neutral">
                      {role}: {count}
                    </Badge>
                  ))}
                </div>
              )}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => clearAiCache.mutate()}
                disabled={clearAiCache.isPending}
              >
                <Trash2 className="w-3 h-3" />
                {clearAiCache.isPending ? "Clearing…" : "Clear cache"}
              </Button>
            </div>
          </CardContent>
        </Card>
      </SlideIn>

      {/* Setup status */}
      <SlideIn direction="up" delay={0.25}>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <RefreshCw className="w-4 h-4" /> Stripe Setup Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            {setup && (
              <div>
                <div className="flex items-center gap-2 mb-3">
                  {setup.all_ok ? (
                    <CheckCircle className="w-4 h-4 text-mint" />
                  ) : (
                    <XCircle className="w-4 h-4 text-warning" />
                  )}
                  <span
                    className={`text-sm font-medium ${
                      setup.all_ok ? "text-mint" : "text-warning"
                    }`}
                  >
                    {setup.all_ok
                      ? "All Stripe objects configured"
                      : "Some objects missing"}
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-2">
                  {Object.entries(setup.settings).map(([key, val]) => (
                    <div
                      key={key}
                      className="flex items-center gap-2 text-xs py-1"
                    >
                      {val.ok ? (
                        <CheckCircle className="w-3.5 h-3.5 text-mint shrink-0" />
                      ) : (
                        <XCircle className="w-3.5 h-3.5 text-danger shrink-0" />
                      )}
                      <span className="text-t-secondary">{key}</span>
                      {val.value && (
                        <span className="font-mono text-t-muted truncate max-w-[200px]">
                          {String(val.value).slice(0, 30)}
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </SlideIn>
    </div>
  );
}
