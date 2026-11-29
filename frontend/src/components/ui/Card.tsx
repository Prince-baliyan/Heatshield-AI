import type { HTMLAttributes, ReactNode } from "react";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  glass?: boolean;
}

export function Card({
  children,
  glass = false,
  className = "",
  ...props
}: CardProps) {
  return (
    <div
      className={[
        "hs-card rounded-xl border border-border-subtle bg-card-bg shadow-[0_4px_20px_-2px_rgba(23,32,51,0.04)]",
        glass ? "hs-card-glass" : "",
        className,
      ].join(" ")}
      {...props}
    >
      {children}
    </div>
  );
}
