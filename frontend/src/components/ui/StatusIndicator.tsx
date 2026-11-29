import type { HTMLAttributes } from "react";

type StatusTone = "success" | "warning" | "danger" | "neutral";

interface StatusIndicatorProps extends HTMLAttributes<HTMLSpanElement> {
  label: string;
  tone?: StatusTone;
  pulse?: boolean;
}

const toneStyles: Record<StatusTone, string> = {
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  neutral: "bg-muted-text",
};

export function StatusIndicator({
  label,
  tone = "neutral",
  pulse = false,
  className = "",
  ...props
}: StatusIndicatorProps) {
  return (
    <span
      className={[
        "inline-flex items-center gap-2 text-xs font-semibold text-secondary-text",
        className,
      ].join(" ")}
      {...props}
    >
      <span
        aria-hidden="true"
        className={[
          "h-2 w-2 rounded-full",
          toneStyles[tone],
          pulse ? "motion-safe:animate-pulse" : "",
        ].join(" ")}
      />
      {label}
    </span>
  );
}
