import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import * as Dialog from "@radix-ui/react-dialog";
import {
  Search,
  Users,
  CreditCard,
  Activity,
  Settings,
  Play,
  Bot,
} from "lucide-react";

const actions = [
  { label: "AgentNow Customers", icon: Users, path: "/m/agentnow" },
  { label: "LinguaAPI Customers", icon: Users, path: "/m/linguaapi" },
  { label: "ScribeAI Customers", icon: Users, path: "/m/scribeai" },
  { label: "Billing", icon: CreditCard, path: "/m/agentnow/billing" },
  { label: "Activity Log", icon: Activity, path: "/activity" },
  { label: "Stripe Setup", icon: Settings, path: "/setup" },
  { label: "Demo Panel", icon: Play, path: "/demo" },
  { label: "AgentNow App", icon: Bot, path: "/agentnow" },
];

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        setOpen((o) => !o);
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, []);

  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 bg-black/60 z-50" />
        <Dialog.Content className="fixed top-[20%] left-1/2 -translate-x-1/2 w-full max-w-lg z-50">
          <Command className="bg-dark-raised border border-dark-border rounded-xl shadow-2xl overflow-hidden">
            <div className="flex items-center gap-2 px-4 border-b border-dark-border">
              <Search className="w-4 h-4 text-t-muted" />
              <Command.Input
                placeholder="Search or jump to…"
                className="flex-1 h-12 bg-transparent text-sm text-t-primary placeholder:text-t-muted outline-none"
              />
              <kbd className="text-[10px] text-t-muted bg-dark-surface px-1.5 py-0.5 rounded">
                ESC
              </kbd>
            </div>
            <Command.List className="max-h-80 overflow-auto p-2">
              <Command.Empty className="px-4 py-8 text-center text-sm text-t-muted">
                No results found.
              </Command.Empty>
              <Command.Group heading="Navigation" className="text-xs text-t-muted px-2 py-1.5">
                {actions.map((a) => (
                  <Command.Item
                    key={a.path}
                    value={a.label}
                    onSelect={() => {
                      navigate(a.path);
                      setOpen(false);
                    }}
                    className="flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm text-t-secondary cursor-pointer data-[selected=true]:bg-dark-surface data-[selected=true]:text-t-primary"
                  >
                    <a.icon className="w-4 h-4" />
                    {a.label}
                  </Command.Item>
                ))}
              </Command.Group>
            </Command.List>
          </Command>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
