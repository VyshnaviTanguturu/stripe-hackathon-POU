import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { PageHeader } from "@/components/shared/PageHeader";
import { EmptyState } from "@/components/shared/EmptyState";
import { Skeleton } from "@/components/ui/skeleton";
import { SlideIn } from "@/components/motion/SlideIn";
import { ScenarioCard } from "./scenarios/ScenarioCard";
import { scenarios } from "./scenarios/scenarioDefinitions";
import type { ScenarioContext } from "./scenarios/scenarioActions";
import { ListChecks, AlertTriangle } from "lucide-react";

interface Buyer {
  id: string;
  external_ref: string;
  name: string;
  is_sample: boolean;
}

interface BuyersResponse {
  buyers: Buyer[];
}

const TENANT = "agentnow";

export default function ScenariosPage() {
  const { data, isLoading, error } = useQuery<BuyersResponse>({
    queryKey: ["merchants", TENANT, "buyers"],
    queryFn: () => apiFetch(`/api/merchants/${TENANT}/buyers`),
  });

  const buyer = data?.buyers?.find((b) => !b.is_sample);

  const baseContext: ScenarioContext | null = buyer
    ? {
        tenantId: TENANT,
        buyerId: buyer.id,
        buyerRef: buyer.external_ref,
      }
    : null;

  if (isLoading) {
    return (
      <div className="space-y-6">
        <PageHeader
          title="Test Scenarios"
          subtitle="Loading buyer data..."
        />
        {[1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-32" />
        ))}
      </div>
    );
  }

  if (error || !baseContext) {
    return (
      <EmptyState
        icon={AlertTriangle}
        title="No buyer found"
        description="Run `make setup && make seed` to create test data, then refresh."
      />
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Test Scenarios"
        subtitle={`Guided reconciliation tests for ${buyer!.name} (${buyer!.external_ref})`}
        actions={
          <div className="flex items-center gap-2 text-xs text-t-muted">
            <ListChecks className="w-4 h-4" />
            {scenarios.length} scenarios
          </div>
        }
      />

      {scenarios.map((scenario, idx) => (
        <SlideIn key={scenario.id} direction="up" delay={idx * 0.05}>
          <ScenarioCard scenario={scenario} baseContext={baseContext} />
        </SlideIn>
      ))}
    </div>
  );
}
