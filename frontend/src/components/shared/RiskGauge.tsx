import { motion } from "framer-motion";
import { cn } from "@/lib/cn";

interface RiskGaugeProps {
  score: number;
  size?: number;
  className?: string;
}

export function RiskGauge({ score, size = 140, className }: RiskGaugeProps) {
  const clampedScore = Math.max(0, Math.min(100, score));
  const color =
    clampedScore < 30 ? "#00D09C" : clampedScore < 60 ? "#F5A524" : "#EB5B3C";
  const label =
    clampedScore < 30 ? "Low" : clampedScore < 60 ? "Medium" : "High";

  // Arc from 225deg to -45deg (270deg sweep)
  const radius = (size - 16) / 2;
  const circumference = radius * 2 * Math.PI;
  const arcLength = circumference * 0.75; // 270deg
  const offset = arcLength - (clampedScore / 100) * arcLength;

  const center = size / 2;

  return (
    <div className={cn("flex flex-col items-center", className)}>
      <svg width={size} height={size} className="overflow-visible">
        {/* Background arc */}
        <circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke="#262B33"
          strokeWidth={8}
          strokeLinecap="round"
          strokeDasharray={`${arcLength} ${circumference}`}
          transform={`rotate(135 ${center} ${center})`}
        />
        {/* Foreground arc */}
        <motion.circle
          cx={center}
          cy={center}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={8}
          strokeLinecap="round"
          strokeDasharray={`${arcLength} ${circumference}`}
          initial={{ strokeDashoffset: arcLength }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.8, ease: "easeOut" }}
          transform={`rotate(135 ${center} ${center})`}
        />
        {/* Score text */}
        <text
          x={center}
          y={center - 4}
          textAnchor="middle"
          className="text-2xl font-semibold tabular-nums"
          fill={color}
        >
          {clampedScore}
        </text>
        <text
          x={center}
          y={center + 14}
          textAnchor="middle"
          className="text-xs"
          fill="#9AA0A6"
        >
          {label}
        </text>
      </svg>
    </div>
  );
}
