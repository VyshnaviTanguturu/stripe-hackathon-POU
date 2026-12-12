import { motion } from "framer-motion";
import { transitions } from "@/lib/motion";
import type { ReactNode } from "react";

interface SlideInProps {
  direction?: "left" | "right" | "up" | "down";
  delay?: number;
  className?: string;
  children: ReactNode;
}

const offsets = {
  left: { x: -20, y: 0 },
  right: { x: 20, y: 0 },
  up: { x: 0, y: -20 },
  down: { x: 0, y: 20 },
};

export function SlideIn({
  direction = "up",
  delay = 0,
  className,
  children,
}: SlideInProps) {
  const offset = offsets[direction];
  return (
    <motion.div
      initial={{ opacity: 0, ...offset }}
      animate={{ opacity: 1, x: 0, y: 0 }}
      transition={{ ...transitions.default, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}
