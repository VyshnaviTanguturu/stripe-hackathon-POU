import { motion } from "framer-motion";
import { transitions } from "@/lib/motion";
import type { ReactNode } from "react";

interface FadeInProps {
  delay?: number;
  className?: string;
  children: ReactNode;
}

export function FadeIn({ delay = 0, className, children }: FadeInProps) {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      transition={{ ...transitions.default, delay }}
      className={className}
    >
      {children}
    </motion.div>
  );
}
