import { useLocation, Link } from "react-router-dom";
import { ChevronRight } from "lucide-react";
import { cn } from "@/lib/cn";

const labels: Record<string, string> = {
  m: "Dashboard",
  voicenow: "VoiceNow",
  linguaapi: "LinguaAPI",
  scribeai: "ScribeAI",
  c: "Customer",
  d: "Dispute",
  usage: "Usage",
  reconcile: "Reconcile",
  receipts: "Receipts",
  disputes: "Disputes",
  billing: "Billing",
  activity: "Activity",
  setup: "Setup",
  demo: "Demo",
};

export function Breadcrumb({ className }: { className?: string }) {
  const location = useLocation();
  const segments = location.pathname.split("/").filter(Boolean);

  const crumbs: { label: string; path: string }[] = [];
  let path = "";
  for (let i = 0; i < segments.length; i++) {
    const seg = segments[i];
    path += `/${seg}`;
    // Skip bare "/m" — it has no route. The next segment (tenant) will get the "Dashboard" label.
    if (seg === "m") continue;
    // Similarly skip bare "/m/:tenant/c" — it has no route on its own
    if (seg === "c") continue;
    const label = labels[seg] || seg;
    crumbs.push({ label, path });
  }

  if (crumbs.length === 0) return null;

  return (
    <nav className={cn("flex items-center gap-1 text-xs", className)}>
      {crumbs.map((crumb, i) => (
        <span key={crumb.path} className="flex items-center gap-1">
          {i > 0 && <ChevronRight className="w-3 h-3 text-t-muted" />}
          {i < crumbs.length - 1 ? (
            <Link
              to={crumb.path}
              className="text-t-muted hover:text-t-secondary transition-colors"
            >
              {crumb.label}
            </Link>
          ) : (
            <span className="text-t-secondary">{crumb.label}</span>
          )}
        </span>
      ))}
    </nav>
  );
}
