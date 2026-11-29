import type { HTMLAttributes, ReactNode } from "react";

type BadgeVariant = "purple" | "cyan" | "orange" | "red" | "green" | "neutral";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  children: ReactNode;
  variant?: BadgeVariant;
}

const variantStyles: Record<BadgeVariant, string> = {
  purple: "border-light-blue bg-light-blue text-primary",
  cyan: "border-light-blue bg-light-blue text-primary",
  orange: "border-warning/20 bg-warning-bg text-warning-text",
  red: "border-danger/20 bg-danger-bg text-danger-text",
  green: "border-success/20 bg-success-bg text-success-text",
  neutral: "border-border-subtle bg-muted-bg text-secondary-text",
};

export function Badge({
  children,
  variant = "neutral",
  className = "",
  ...props
}: BadgeProps) {
  return (
    <span
      className={[
        "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold",
        variantStyles[variant],
        className,
      ].join(" ")}
      {...props}
    >
      {children}
    </span>
  );
}
