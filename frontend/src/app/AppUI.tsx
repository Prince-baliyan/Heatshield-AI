import type { ReactNode } from "react";
import { ApiError } from "../services/api";
import { Badge, Button, Card } from "../components/ui";

export function PageHeading({
  eyebrow = "HeatShield application",
  title,
  description,
  action,
}: {
  eyebrow?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}) {
  return (
    <div className="hs-page-header mb-6 flex flex-wrap items-center justify-between gap-4">
      <div>
        <p className="mb-1 text-sm font-medium text-secondary-text">{eyebrow}</p>
        <h1 className="font-display text-[28px] font-bold leading-9 tracking-[-0.3px] text-primary-text sm:text-4xl">
          {title}
        </h1>
        {description && (
          <p className="mt-2 max-w-3xl text-sm leading-6 text-secondary-text sm:text-base">
            {description}
          </p>
        )}
      </div>
      {action}
    </div>
  );
}

export function LoadingPanel({ label = "Loading live data…" }: { label?: string }) {
  return (
    <Card className="space-y-4 p-6" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      <div className="h-3 w-40 animate-pulse rounded bg-muted-bg" />
      <div className="h-3 w-3/4 animate-pulse rounded bg-muted-bg" />
      <div className="h-3 w-1/2 animate-pulse rounded bg-muted-bg" />
    </Card>
  );
}

export function ErrorPanel({
  error,
  retry,
}: {
  error: unknown;
  retry?: () => void;
}) {
  const message =
    error instanceof ApiError || error instanceof Error
      ? error.message
      : "The request could not be completed.";
  return (
    <Card className="border-danger/20 bg-danger-bg p-6">
      <p role="alert" className="text-sm leading-6 text-danger-text">
        {message}
      </p>
      {retry && (
        <Button
          variant="secondary"
          size="sm"
          className="mt-4"
          onClick={retry}
        >
          Retry
        </Button>
      )}
    </Card>
  );
}

export function EmptyState({
  title,
  detail,
}: {
  title: string;
  detail: string;
}) {
  return (
    <div className="rounded-xl border border-dashed border-border-subtle bg-card-bg px-5 py-10 text-center">
      <p className="font-semibold text-primary-text">{title}</p>
      <p className="mx-auto mt-2 max-w-xl text-sm leading-6 text-secondary-text">
        {detail}
      </p>
    </div>
  );
}

export function DataClassBadge({ value }: { value: string }) {
  const variant =
    value === "illustrative"
      ? "orange"
      : value === "unavailable"
        ? "neutral"
        : value === "observed"
          ? "green"
          : "cyan";
  const label =
    value === "illustrative"
      ? "ILLUSTRATIVE DEMO"
      : value.replaceAll("_", " ");
  return <Badge variant={variant}>{label}</Badge>;
}

export function AssessmentStatusBadge({ value }: { value: string }) {
  const variant =
    value === "SCORED"
      ? "green"
      : value === "INSUFFICIENT_DATA"
        ? "orange"
        : value === "REVIEW_REQUIRED"
          ? "purple"
          : "neutral";
  return <Badge variant={variant}>{value.replaceAll("_", " ")}</Badge>;
}

export function PriorityBadge({ value }: { value: string | null }) {
  const variant =
    value === "high"
      ? "red"
      : value === "medium"
        ? "orange"
        : value === "low"
          ? "cyan"
          : "neutral";
  return <Badge variant={variant}>{value ?? "Priority unavailable"}</Badge>;
}

export function formatNumber(value: string | null) {
  if (value === null) return "—";
  const numericValue = Number(value);
  return Number.isFinite(numericValue)
    ? new Intl.NumberFormat(undefined, { maximumFractionDigits: 2 }).format(
        numericValue,
      )
    : value;
}

export function formatPercent(value: string | null) {
  const formatted = formatNumber(value);
  return formatted === "—" ? formatted : `${formatted}%`;
}

export function formatCategory(value: string | null) {
  return value
    ? value
        .replaceAll("_", " ")
        .replace(/\b\w/g, (letter) => letter.toUpperCase())
    : "—";
}

export function formatAreaType(areaType: string | null | undefined) {
  const normalized = typeof areaType === "string" ? areaType.trim() : "";
  return normalized || "unspecified";
}

export function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

export function Table({
  headers,
  children,
}: {
  headers: string[];
  children: ReactNode;
}) {
  return (
    <div
      role="region"
      aria-label="Scrollable data table"
      tabIndex={0}
      className="hs-table-scroll max-w-full min-w-0 overflow-x-auto rounded-xl border border-border-subtle bg-card-bg"
    >
      <table className="hs-data-table w-full min-w-[680px] border-collapse text-left text-sm text-primary-text">
        <thead className="border-b border-border-subtle bg-muted-bg text-xs tracking-wide text-secondary-text">
          <tr>
            {headers.map((header) => (
              <th key={header} scope="col" className="px-4 py-3 font-semibold">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border-subtle">{children}</tbody>
      </table>
    </div>
  );
}
