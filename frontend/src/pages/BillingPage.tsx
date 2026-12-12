import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { money } from "../lib/format";
import { PageHeader } from "@/components/shared/PageHeader";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { MonoId } from "@/components/shared/MonoId";
import { Skeleton } from "@/components/ui/skeleton";
import { CreditCard, Gift, Calendar } from "lucide-react";

interface Merchant {
  id: string;
  name: string;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  stripe_schedule_id: string | null;
  credit_grant_id: string | null;
}

export default function BillingPage() {
  const { tenantId = "voicenow" } = useParams();

  const { data: merchants = [] } = useQuery<Merchant[]>({
    queryKey: ["merchants"],
    queryFn: () => apiFetch("/api/merchants"),
  });

  const merchant = merchants.find((m) => m.id === tenantId);

  if (!merchant) {
    return (
      <div className="space-y-6">
        <Skeleton className="h-8 w-64" />
        <div className="grid grid-cols-2 gap-4">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Billing — ${merchant.name}`}
        subtitle="Stripe subscription, pricing tiers, and credit grants"
      />

      {/* Stripe IDs */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CreditCard className="w-4 h-4" />
            Stripe Objects (Hat A)
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 gap-4 text-sm">
            {[
              { label: "Customer ID", value: merchant.stripe_customer_id },
              { label: "Subscription", value: merchant.stripe_subscription_id },
              { label: "Schedule", value: merchant.stripe_schedule_id },
              { label: "Credit grant", value: merchant.credit_grant_id },
            ].map((item) => (
              <div key={item.label} className="flex flex-col gap-0.5">
                <span className="text-xs text-t-muted">{item.label}</span>
                {item.value ? (
                  <MonoId id={item.value} />
                ) : (
                  <span className="text-xs text-t-muted">—</span>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Pricing tiers */}
      <Card>
        <CardHeader>
          <CardTitle>ProofOfUse Pricing (Hat A)</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {[
            { name: "Platform fee", desc: "Monthly base", amount: money(4900), suffix: "/mo" },
            { name: "Sealed events", desc: "Usage-based metered", amount: money(10), suffix: "/event" },
            { name: "Evidence packs", desc: "Per dispute defense", amount: money(2500), suffix: "/pack" },
          ].map((tier) => (
            <div
              key={tier.name}
              className="flex items-center justify-between p-3 bg-dark-surface rounded-lg border border-dark-border/50"
            >
              <div>
                <div className="text-sm font-medium text-t-primary">{tier.name}</div>
                <div className="text-xs text-t-muted">{tier.desc}</div>
              </div>
              <div className="text-lg font-semibold text-t-primary tabular-nums">
                {tier.amount}
                <span className="text-xs text-t-muted font-normal">{tier.suffix}</span>
              </div>
            </div>
          ))}
        </CardContent>
      </Card>

      {/* Credit grant */}
      {merchant.credit_grant_id && (
        <Card className="border-mint/20">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-mint">
              <Gift className="w-4 h-4" />
              Credit Grant
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-t-secondary">
              3 free evidence packs ({money(7500)} credit) granted on signup.
            </p>
            <div className="mt-2">
              <MonoId id={merchant.credit_grant_id} />
            </div>
          </CardContent>
        </Card>
      )}

      {/* Schedule info */}
      {merchant.stripe_schedule_id && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Calendar className="w-4 h-4" />
              Subscription Schedule
            </CardTitle>
          </CardHeader>
          <CardContent>
            <p className="text-sm text-t-secondary">
              Free trial → Standard pricing. Auto-transitions managed by Stripe.
            </p>
            <div className="mt-2">
              <MonoId id={merchant.stripe_schedule_id} />
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
