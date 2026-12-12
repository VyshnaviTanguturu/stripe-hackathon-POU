import { motion, AnimatePresence } from "framer-motion";
import { CheckCircle } from "lucide-react";
import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

interface PulseTransitionProps {
  matched: boolean;
  className?: string;
  children: ReactNode;
}

export function PulseTransition({
  matched,
  className,
  children,
}: PulseTransitionProps) {
  return (
    <div
      className={cn(
        "relative rounded-xl border transition-all duration-500",
        matched
          ? "border-mint/40 animate-pulse-glow"
          : "border-danger/40 animate-pulse-red",
        className
      )}
    >
      {children}
      <AnimatePresence>
        {matched && (
          <motion.div
            initial={{ opacity: 0, scale: 0.5 }}
            animate={{ opacity: 1, scale: 1 }}
            exit={{ opacity: 0 }}
            className="absolute -top-2 -right-2"
          >
            <CheckCircle className="w-5 h-5 text-mint fill-dark-base" />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
