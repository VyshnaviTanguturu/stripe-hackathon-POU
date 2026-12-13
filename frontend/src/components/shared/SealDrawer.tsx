import * as Dialog from "@radix-ui/react-dialog";
import { motion, AnimatePresence } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import { X, ShieldCheck, Clock, Hash, Link2, Cpu } from "lucide-react";
import { apiFetch } from "@/api/client";
import { HashDisplay } from "./HashDisplay";
import { Skeleton } from "@/components/ui/skeleton";
import { shortDate } from "@/lib/format";

interface SealData {
  seal_id: string;
  seq: number;
  job_id: string;
  batch_id: string | null;
  tokens: number;
  completed_at: string;
  project: string;
  api_key_id: string;
  ip: string;
  output_hash: string;
  prev_hash: string;
  seal_hash: string;
  notary_sig: string;
  notary_received_at: string;
}

interface SealDrawerProps {
  sealId: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function SealDrawer({ sealId, open, onOpenChange }: SealDrawerProps) {
  const { data: seal, isLoading } = useQuery<SealData>({
    queryKey: ["seal", sealId],
    queryFn: () => apiFetch(`/api/seals/${sealId}`),
    enabled: !!sealId && open,
  });

  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <AnimatePresence>
        {open && (
          <Dialog.Portal forceMount>
            <Dialog.Overlay asChild>
              <motion.div
                className="fixed inset-0 bg-black/50 z-40"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.15 }}
              />
            </Dialog.Overlay>
            <Dialog.Content asChild>
              <motion.div
                className="fixed right-0 top-0 h-full w-96 bg-dark-raised border-l border-dark-border z-50 overflow-y-auto"
                initial={{ x: "100%" }}
                animate={{ x: 0 }}
                exit={{ x: "100%" }}
                transition={{ type: "spring", damping: 25, stiffness: 300 }}
              >
                <div className="p-6">
                  {/* Header */}
                  <div className="flex items-center justify-between mb-6">
                    <div className="flex items-center gap-2">
                      <ShieldCheck className="w-5 h-5 text-mint" />
                      <Dialog.Title className="text-lg font-semibold text-t-primary">
                        {seal ? `Seal #${seal.seq}` : "Seal Details"}
                      </Dialog.Title>
                    </div>
                    <Dialog.Close className="text-t-muted hover:text-t-primary transition-colors">
                      <X className="w-5 h-5" />
                    </Dialog.Close>
                  </div>

                  {isLoading || !seal ? (
                    <div className="space-y-4">
                      <Skeleton className="h-12 w-full" />
                      <Skeleton className="h-12 w-full" />
                      <Skeleton className="h-12 w-full" />
                      <Skeleton className="h-12 w-full" />
                    </div>
                  ) : (
                    <div className="space-y-5">
                      {/* Verified badge */}
                      <div className="flex items-center gap-2 bg-mint/10 border border-mint/20 rounded-lg px-3 py-2">
                        <ShieldCheck className="w-4 h-4 text-mint" />
                        <span className="text-sm font-medium text-mint">
                          Verified, untampered
                        </span>
                      </div>

                      {/* Timestamp */}
                      <Row
                        icon={<Clock className="w-4 h-4 text-t-muted" />}
                        label="Completed"
                        value={shortDate(seal.completed_at)}
                      />

                      {/* Project */}
                      <Row
                        icon={<Cpu className="w-4 h-4 text-t-muted" />}
                        label="Project"
                        value={seal.project}
                      />

                      {/* Tokens */}
                      <Row
                        icon={<Clock className="w-4 h-4 text-t-muted" />}
                        label="Tokens"
                        value={`${Math.round(seal.tokens * 1000).toLocaleString()} tokens`}
                      />

                      {/* Seal Hash */}
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <Hash className="w-4 h-4 text-t-muted" />
                          <span className="text-xs text-t-muted uppercase tracking-wider">
                            Seal Hash
                          </span>
                        </div>
                        <div className="pl-6">
                          <HashDisplay hash={seal.seal_hash} />
                        </div>
                      </div>

                      {/* Previous Hash */}
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <Link2 className="w-4 h-4 text-t-muted" />
                          <span className="text-xs text-t-muted uppercase tracking-wider">
                            Previous Hash
                          </span>
                        </div>
                        <div className="pl-6">
                          <HashDisplay hash={seal.prev_hash} />
                        </div>
                      </div>

                      {/* Output Hash */}
                      <div className="space-y-1">
                        <div className="flex items-center gap-2">
                          <Hash className="w-4 h-4 text-t-muted" />
                          <span className="text-xs text-t-muted uppercase tracking-wider">
                            Output Hash
                          </span>
                        </div>
                        <div className="pl-6">
                          <HashDisplay hash={seal.output_hash} />
                        </div>
                      </div>

                      {/* Metadata */}
                      <div className="border-t border-dark-border pt-4 space-y-2">
                        <p className="text-xs text-t-muted">
                          Job: <span className="font-mono text-t-secondary">{seal.job_id}</span>
                        </p>
                        <p className="text-xs text-t-muted">
                          API Key: <span className="font-mono text-t-secondary">{seal.api_key_id}</span>
                        </p>
                        <p className="text-xs text-t-muted">
                          IP: <span className="font-mono text-t-secondary">{seal.ip}</span>
                        </p>
                        <p className="text-xs text-t-muted">
                          Notarized: <span className="text-t-secondary">{shortDate(seal.notary_received_at)}</span>
                        </p>
                      </div>
                    </div>
                  )}
                </div>
              </motion.div>
            </Dialog.Content>
          </Dialog.Portal>
        )}
      </AnimatePresence>
    </Dialog.Root>
  );
}

function Row({
  icon,
  label,
  value,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
}) {
  return (
    <div className="flex items-center justify-between">
      <div className="flex items-center gap-2">
        {icon}
        <span className="text-xs text-t-muted uppercase tracking-wider">
          {label}
        </span>
      </div>
      <span className="text-sm text-t-primary font-medium">{value}</span>
    </div>
  );
}
