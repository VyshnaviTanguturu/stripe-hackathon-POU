import { Copy } from "lucide-react";
import { toast } from "sonner";
import { copyToClipboard } from "@/lib/format";
import { Tooltip, TooltipTrigger, TooltipContent } from "@/components/ui/tooltip";
import { cn } from "@/lib/cn";

interface MonoIdProps {
  id: string;
  truncate?: number;
  className?: string;
}

export function MonoId({ id, truncate = 20, className }: MonoIdProps) {
  const display = id.length > truncate ? `${id.slice(0, truncate)}…` : id;

  const handleCopy = async () => {
    await copyToClipboard(id);
    toast.success("Copied to clipboard");
  };

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          onClick={handleCopy}
          className={cn(
            "inline-flex items-center gap-1 font-mono text-xs text-t-muted hover:text-t-secondary transition-colors group",
            className
          )}
        >
          <span>{display}</span>
          <Copy className="w-3 h-3 opacity-0 group-hover:opacity-100 transition-opacity" />
        </button>
      </TooltipTrigger>
      <TooltipContent>
        <span className="font-mono text-xs">{id}</span>
        <br />
        <span className="text-t-muted">Click to copy</span>
      </TooltipContent>
    </Tooltip>
  );
}
