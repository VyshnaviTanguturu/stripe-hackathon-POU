import { useEffect, useState } from "react";

interface CountdownTimerProps {
  durationMs: number;
  running: boolean;
}

export function CountdownTimer({ durationMs, running }: CountdownTimerProps) {
  const [elapsed, setElapsed] = useState(0);

  useEffect(() => {
    if (!running) {
      setElapsed(0);
      return;
    }
    const start = Date.now();
    const interval = setInterval(() => {
      const e = Date.now() - start;
      setElapsed(Math.min(e, durationMs));
    }, 50);
    return () => clearInterval(interval);
  }, [running, durationMs]);

  const progress = durationMs > 0 ? elapsed / durationMs : 0;
  const remaining = Math.max(0, (durationMs - elapsed) / 1000);

  return (
    <div className="flex items-center gap-3 mt-2">
      <div className="flex-1 h-1.5 rounded-full bg-dark-surface overflow-hidden">
        <div
          className="h-full rounded-full bg-mint transition-[width] duration-100"
          style={{ width: `${progress * 100}%` }}
        />
      </div>
      <span className="text-xs tabular-nums text-t-muted w-10 text-right">
        {remaining.toFixed(1)}s
      </span>
    </div>
  );
}
