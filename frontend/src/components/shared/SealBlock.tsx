import { Lock, AlertTriangle } from "lucide-react";
import { HashDisplay } from "./HashDisplay";
import { ShimmerBlock } from "@/components/motion/ShimmerBlock";
import { ShakeBlock } from "@/components/motion/ShakeBlock";
import { cn } from "@/lib/cn";

interface SealBlockProps {
  sealId: string;
  hash: string;
  seq: number;
  tokens?: number;
  project?: string;
  isNew?: boolean;
  isTampered?: boolean;
  className?: string;
}

export function SealBlock({
  sealId,
  hash,
  seq,
  tokens,
  project,
  isNew = false,
  isTampered = false,
  className,
}: SealBlockProps) {
  const inner = (
    <div
      data-seal-id={sealId}
      className={cn(
        "relative rounded-lg border px-3 py-2 min-w-[140px]",
        isTampered
          ? "border-danger bg-danger/5"
          : "border-dark-border bg-dark-raised",
        className
      )}
    >
      <div className="flex items-center gap-1.5 mb-1">
        {isTampered ? (
          <AlertTriangle className="w-3.5 h-3.5 text-danger" />
        ) : (
          <Lock className="w-3.5 h-3.5 text-mint" />
        )}
        <span className="text-xs font-medium text-t-secondary">#{seq}</span>
      </div>
      <HashDisplay hash={hash} className="text-[10px]" />
      {(tokens || project) && (
        <div className="mt-1 text-[10px] text-t-muted">
          {tokens && <span>{Math.round(tokens * 1000).toLocaleString()} tokens</span>}
          {tokens && project && <span> · </span>}
          {project && <span>{project}</span>}
        </div>
      )}
    </div>
  );

  if (isTampered) {
    return <ShakeBlock active>{inner}</ShakeBlock>;
  }
  if (isNew) {
    return <ShimmerBlock>{inner}</ShimmerBlock>;
  }
  return inner;
}
