import { Outlet, NavLink, useParams } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { apiFetch } from "../api/client";
import {
  Users,
  CreditCard,
  Activity,
  Settings,
  Play,
  ListChecks,
  Search,
  Shield,
  Eye,
  Mic,
  Diamond,
  Sun,
  Moon,
} from "lucide-react";
import { MerchantSwitcher } from "./layout/MerchantSwitcher";
import { SyncIndicator } from "./layout/SyncIndicator";
import { Breadcrumb } from "./layout/Breadcrumb";
import { CommandPalette } from "./layout/CommandPalette";
import { Separator } from "./ui/separator";
import { Badge } from "./ui/badge";
import { TooltipProvider } from "./ui/tooltip";
import { cn } from "@/lib/cn";
import { useTheme } from "@/lib/theme";

const navItems = [
  { label: "Customers", icon: Users, to: (t: string) => `/m/${t}` },
  { label: "Billing", icon: CreditCard, to: (t: string) => `/m/${t}/billing` },
  { label: "Activity", icon: Activity, to: () => "/activity" },
  { label: "Stripe setup", icon: Settings, to: () => "/setup" },
  { label: "Demo panel", icon: Play, to: () => "/demo" },
  { label: "Test Scenarios", icon: ListChecks, to: () => "/scenarios" },
];

interface DemoStatus {
  clock_id: string | null;
  clock_time: string | null;
  mode: string;
}

export default function AppShell() {
  const { tenantId } = useParams();
  const tenant = tenantId ?? "voicenow";
  const qc = useQueryClient();

  const { data: demoStatus } = useQuery<DemoStatus>({
    queryKey: ["demo-status"],
    queryFn: () => apiFetch("/api/demo/status"),
    refetchInterval: 10000,
  });

  const toggleMode = useMutation({
    mutationFn: () => apiFetch(`/api/tenants/${tenant}/mode`, { method: "POST" }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["demo-status"] });
      qc.invalidateQueries({ queryKey: ["merchants"] });
    },
  });

  const { theme, toggleTheme } = useTheme();
  const mode = demoStatus?.mode || "observe";
  const clockTime = demoStatus?.clock_time
    ? new Date(demoStatus.clock_time).toLocaleString()
    : "—";

  return (
    <TooltipProvider delayDuration={150}>
      <div className="min-h-screen flex bg-dark-base">
        {/* Left Sidebar */}
        <aside className="w-56 shrink-0 flex flex-col border-r border-dark-border bg-dark-base">
          {/* Logo */}
          <div className="px-4 py-4">
            <div className="flex items-center gap-2">
              <Diamond className="w-5 h-5 text-mint" />
              <span className="font-semibold text-sm text-t-primary">ProofOfUse</span>
            </div>
          </div>

          <Separator />

          {/* Merchant switcher */}
          <div className="px-2 py-3">
            <MerchantSwitcher current={tenant} />
          </div>

          <Separator />

          {/* Nav items */}
          <nav className="flex-1 px-2 py-3 space-y-0.5">
            {navItems.map((item) => (
              <NavLink
                key={item.label}
                to={item.to(tenant)}
                end={item.label === "Customers"}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors",
                    isActive
                      ? "bg-mint/10 text-mint font-medium"
                      : "text-t-secondary hover:bg-dark-raised hover:text-t-primary"
                  )
                }
              >
                <item.icon className="w-4 h-4" />
                {item.label}
              </NavLink>
            ))}

            <Separator className="my-3" />

            <NavLink
              to="/voicenow"
              target="_blank"
              className="flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm text-t-secondary hover:bg-dark-raised hover:text-t-primary transition-colors"
            >
              <Mic className="w-4 h-4" />
              VoiceNow App
            </NavLink>
          </nav>

          {/* Bottom section */}
          <div className="px-3 pb-4 space-y-3">
            {/* Mode toggle */}
            <button
              onClick={() => toggleMode.mutate()}
              className={cn(
                "w-full flex items-center gap-2 px-3 py-2 rounded-lg text-xs transition-colors",
                mode === "guard"
                  ? "bg-danger/10 text-danger hover:bg-danger/20"
                  : "bg-mint/10 text-mint hover:bg-mint/20"
              )}
            >
              {mode === "guard" ? (
                <Shield className="w-3.5 h-3.5" />
              ) : (
                <Eye className="w-3.5 h-3.5" />
              )}
              <span className="font-medium">
                {mode === "guard" ? "Guard mode" : "Observe mode"}
              </span>
            </button>

            {/* Stripe connection */}
            <div className="flex items-center gap-1.5 px-2">
              <span className="relative flex h-1.5 w-1.5">
                <span className="relative inline-flex rounded-full h-1.5 w-1.5 bg-mint" />
              </span>
              <span className="text-[10px] text-t-muted">Stripe · Connected · test mode</span>
            </div>
          </div>
        </aside>

        {/* Main area */}
        <div className="flex-1 flex flex-col min-w-0">
          {/* Top bar */}
          <header className="h-12 shrink-0 flex items-center justify-between px-5 border-b border-dark-border bg-dark-surface">
            <Breadcrumb />

            {/* Search trigger */}
            <button
              onClick={() => {
                document.dispatchEvent(
                  new KeyboardEvent("keydown", { key: "k", metaKey: true })
                );
              }}
              className="flex items-center gap-2 px-3 py-1.5 rounded-lg border border-dark-border bg-dark-base text-xs text-t-muted hover:border-t-muted transition-colors"
            >
              <Search className="w-3.5 h-3.5" />
              <span>Search…</span>
              <kbd className="text-[10px] bg-dark-surface px-1 py-0.5 rounded ml-4">
                ⌘K
              </kbd>
            </button>

            <div className="flex items-center gap-3">
              <button
                onClick={toggleTheme}
                className="p-1.5 rounded-lg hover:bg-dark-raised transition-colors"
                title={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
              >
                {theme === "dark" ? (
                  <Sun className="w-4 h-4 text-t-secondary" />
                ) : (
                  <Moon className="w-4 h-4 text-t-secondary" />
                )}
              </button>
              <SyncIndicator connected={!!demoStatus} />
              <span className="text-xs text-t-muted tabular-nums">{clockTime}</span>
              <Badge variant="warning" className="text-[10px]">
                Sandbox
              </Badge>
            </div>
          </header>

          {/* Page content */}
          <main className="flex-1 overflow-auto p-6">
            <Outlet />
          </main>
        </div>

        {/* Command palette */}
        <CommandPalette />
      </div>
    </TooltipProvider>
  );
}
