import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { CheckCircle, XCircle, RefreshCw } from "lucide-react";
import { PageHeader } from "@/components/shared/PageHeader";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { MonoId } from "@/components/shared/MonoId";
import { Skeleton } from "@/components/ui/skeleton";
import { Badge } from "@/components/ui/badge";
import { SlideIn } from "@/components/motion/SlideIn";

interface SetupStatus {
  settings: Record<string, { value: string | null; ok: boolean }>;
  all_ok: boolean;
}

export default function SetupPage() {
  const { data: setup, isLoading, refetch } = useQuery<SetupStatus>({
    queryKey: ["setup-status"],
    queryFn: () => apiFetch("/api/demo/setup/status"),
  });

  const hatA = ["product_pou", "meter_pou_seals", "meter_pou_packs", "price_pou_monthly", "price_pou_seals", "price_pou_packs", "cus_agentnow"];
  const hatB = ["product_an", "meter_an", "price_an_standard", "price_an_volume", "clock_acme", "cus_acme", "cus_globex", "cus_initech", "sub_acme", "sub_globex", "sub_initech"];

  const renderGroup = (title: string, keys: string[]) => (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardContent className="space-y-1">
        {keys.map((key, i) => {
          const item = setup?.settings[key];
          return (
            <SlideIn key={key} direction="left" delay={i * 0.03}>
              <div className="flex items-center gap-3 py-1.5 text-sm">
                {item?.ok ? (
                  <CheckCircle className="w-4 h-4 text-mint shrink-0" />
                ) : (
                  <XCircle className="w-4 h-4 text-danger shrink-0" />
                )}
                <span className="w-44 text-t-muted text-xs">{key}</span>
                {item?.value ? (
                  <MonoId id={String(item.value).slice(0, 50)} truncate={40} />
                ) : (
                  <span className="text-xs text-t-muted">Not set</span>
                )}
              </div>
            </SlideIn>
          );
        })}
      </CardContent>
    </Card>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Stripe Setup"
        subtitle="Idempotent configuration status for all Stripe objects"
        actions={
          <Button variant="secondary" size="sm" onClick={() => refetch()}>
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </Button>
        }
      />

      {isLoading && (
        <div className="space-y-4">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      )}

      {setup && (
        <>
          <Badge
            variant={setup.all_ok ? "success" : "warning"}
            className="text-sm px-4 py-2"
          >
            {setup.all_ok
              ? "All Stripe objects configured. Ready for demo."
              : "Some objects missing. Run `make setup` to create them."}
          </Badge>

          {renderGroup("Hat A — ProofOfUse (platform)", hatA)}
          {renderGroup("Hat B — AgentNow (merchant)", hatB)}
        </>
      )}

      <Card className="border-dark-border/50">
        <CardContent className="pt-5">
          <p className="text-xs text-t-muted font-medium mb-2">Setup commands:</p>
          <code className="block bg-dark-surface border border-dark-border rounded-lg p-3 text-xs font-mono text-mint">
            make setup    # Creates all Stripe objects idempotently
            <br />
            make seed     # Seeds database with tenants + buyers
          </code>
        </CardContent>
      </Card>
    </div>
  );
}
