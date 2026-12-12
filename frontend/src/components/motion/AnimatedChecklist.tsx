import { motion } from "framer-motion";
import { Check } from "lucide-react";
import { cn } from "@/lib/cn";

interface ChecklistItem {
  label: string;
  done: boolean;
}

interface AnimatedChecklistProps {
  items: ChecklistItem[];
  staggerMs?: number;
  className?: string;
}

export function AnimatedChecklist({
  items,
  staggerMs = 100,
  className,
}: AnimatedChecklistProps) {
  return (
    <div className={cn("space-y-2", className)}>
      {items.map((item, i) => (
        <motion.div
          key={item.label}
          initial={{ opacity: 0, x: -12 }}
          animate={{ opacity: 1, x: 0 }}
          transition={{ delay: (i * staggerMs) / 1000, duration: 0.2 }}
          className="flex items-center gap-2 text-sm"
        >
          <motion.div
            initial={{ scale: 0 }}
            animate={{ scale: item.done ? 1 : 0.8 }}
            transition={{ type: "spring", stiffness: 400, damping: 15, delay: (i * staggerMs) / 1000 + 0.1 }}
            className={cn(
              "w-5 h-5 rounded-full flex items-center justify-center shrink-0",
              item.done
                ? "bg-mint/20 text-mint"
                : "bg-dark-surface text-t-muted"
            )}
          >
            {item.done && <Check className="w-3 h-3" />}
          </motion.div>
          <span className={cn(item.done ? "text-t-primary" : "text-t-muted")}>
            {item.label}
          </span>
        </motion.div>
      ))}
    </div>
  );
}
