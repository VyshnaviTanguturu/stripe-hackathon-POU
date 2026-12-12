import { motion, AnimatePresence } from "framer-motion";
import type { ReactNode } from "react";

interface TypeWriterProps {
  items: ReactNode[];
  staggerMs?: number;
  className?: string;
}

export function TypeWriter({
  items,
  staggerMs = 150,
  className,
}: TypeWriterProps) {
  return (
    <div className={className}>
      <AnimatePresence>
        {items.map((item, i) => (
          <motion.div
            key={i}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: (i * staggerMs) / 1000, duration: 0.2 }}
          >
            {item}
          </motion.div>
        ))}
      </AnimatePresence>
    </div>
  );
}
