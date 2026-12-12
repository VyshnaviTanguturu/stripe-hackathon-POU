import { useState, useRef, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { ChevronDown, Mic, Languages, PenTool } from "lucide-react";
import { cn } from "@/lib/cn";

const merchants = [
  { id: "voicenow", name: "VoiceNow", tagline: "Speech-to-text API", icon: Mic },
  { id: "linguaapi", name: "LinguaAPI", tagline: "Translation platform", icon: Languages },
  { id: "scribeai", name: "ScribeAI", tagline: "Document processing", icon: PenTool },
];

interface MerchantSwitcherProps {
  current: string;
}

export function MerchantSwitcher({ current }: MerchantSwitcherProps) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();

  const active = merchants.find((m) => m.id === current) ?? merchants[0];

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  return (
    <div className="relative" ref={ref}>
      <button
        onClick={() => setOpen(!open)}
        className="w-full flex items-center gap-2.5 px-3 py-2.5 rounded-lg hover:bg-dark-raised transition-colors text-left"
      >
        <div className="w-8 h-8 rounded-lg bg-mint/10 flex items-center justify-center shrink-0">
          <active.icon className="w-4 h-4 text-mint" />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm font-medium text-t-primary truncate">{active.name}</p>
          <p className="text-[10px] text-t-muted truncate">{active.tagline}</p>
        </div>
        <ChevronDown className={cn("w-4 h-4 text-t-muted transition-transform", open && "rotate-180")} />
      </button>

      {open && (
        <div className="absolute top-full left-0 right-0 mt-1 bg-dark-raised border border-dark-border rounded-lg shadow-xl z-50 overflow-hidden">
          {merchants.map((m) => (
            <button
              key={m.id}
              onClick={() => {
                navigate(`/m/${m.id}`);
                setOpen(false);
              }}
              className={cn(
                "w-full flex items-center gap-2.5 px-3 py-2.5 hover:bg-dark-surface transition-colors text-left",
                m.id === current && "bg-dark-surface"
              )}
            >
              <div className="w-7 h-7 rounded-lg bg-mint/10 flex items-center justify-center shrink-0">
                <m.icon className="w-3.5 h-3.5 text-mint" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm text-t-primary truncate">{m.name}</p>
                <p className="text-[10px] text-t-muted truncate">{m.tagline}</p>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
