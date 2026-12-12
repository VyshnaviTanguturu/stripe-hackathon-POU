import { cn } from "@/lib/cn";

interface SyncIndicatorProps {
  connected?: boolean;
  className?: string;
}

export function SyncIndicator({ connected = true, className }: SyncIndicatorProps) {
  return (
    <div className={cn("flex items-center gap-1.5", className)}>
      <span className="relative flex h-2 w-2">
        {connected && (
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-mint opacity-75" />
        )}
        <span
          className={cn(
            "relative inline-flex rounded-full h-2 w-2",
            connected ? "bg-mint" : "bg-warning"
          )}
        />
      </span>
      <span className="text-xs text-t-muted">
        {connected ? "Notary in sync" : "Syncing…"}
      </span>
    </div>
  );
}
