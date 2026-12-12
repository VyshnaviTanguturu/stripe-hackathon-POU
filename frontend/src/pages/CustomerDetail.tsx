import { useParams, NavLink, Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import { ArrowLeft, Clock } from "lucide-react";
import { MonoId } from "@/components/shared/MonoId";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/cn";

interface BuyerDetail {
  id: string;
  tenant_id: string;
  external_ref: string;
  name: string;
  country: string;
  stripe_customer_id: string;
  price_label: string;
  unit_amount_cents: number;
  test_clock_id: string | null;
}

export default function CustomerDetail() {
  const { tenantId = "voicenow", buyerId = "" } = useParams();

  const { data: buyer } = useQuery<BuyerDetail>({
    queryKey: ["buyer", buyerId],
    queryFn: () => apiFetch(`/api/buyers/${buyerId}`),
  });

  if (!buyer) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-6 w-32" />
        <Skeleton className="h-20" />
        <Skeleton className="h-10 w-80" />
      </div>
    );
  }

  const tabs = [
    { label: "Usage", to: "usage" },
    { label: "Reconcile", to: "reconcile" },
    { label: "Receipts", to: "receipts" },
    { label: "Disputes", to: "disputes" },
  ];

  return (
    <div>
      {/* Back link */}
      <NavLink to={`/m/${tenantId}`}>
        <Button variant="ghost" size="sm" className="mb-4 -ml-2">
          <ArrowLeft className="w-3.5 h-3.5" />
          {tenantId} customers
        </Button>
      </NavLink>

      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h1 className="text-xl font-semibold text-t-primary">{buyer.name}</h1>
          <div className="flex items-center gap-3 mt-1">
            <span className="text-sm text-t-muted">{buyer.country}</span>
            <MonoId id={buyer.stripe_customer_id} />
            <Badge variant="neutral">{buyer.price_label}</Badge>
            {buyer.test_clock_id && (
              <Badge variant="warning" className="flex items-center gap-1">
                <Clock className="w-3 h-3" />
                Test clock
              </Badge>
            )}
          </div>
        </div>
      </div>

      {/* Pill tabs */}
      <div className="flex gap-1 p-1 bg-dark-surface rounded-full w-fit mb-6">
        {tabs.map((t) => (
          <NavLink
            key={t.to}
            to={`/m/${tenantId}/c/${buyerId}/${t.to}`}
            className={({ isActive }) =>
              cn(
                "px-4 py-1.5 rounded-full text-sm font-medium transition-colors",
                isActive
                  ? "bg-mint text-dark-base"
                  : "text-t-secondary hover:text-t-primary"
              )
            }
          >
            {t.label}
          </NavLink>
        ))}
      </div>

      {/* Tab content */}
      <Outlet />
    </div>
  );
}
