import { useEffect, useState, type ReactNode } from "react";
import { useAuth } from "../auth/AuthContext";
import {
  assessmentExportUrl,
  districtAssessmentExportUrl,
  getDataSources,
  getDataReadiness,
  getDatasets,
  getAllAssessments,
  getAreaList,
  getAssessments,
  getAssessmentDetail,
  getDistrictAssessmentDetail,
  getDistrictAssessments,
  getCities,
  getIndicatorObservations,
  getForecastRisk,
  getDistrictRisk,
  compareAreas,
  type AppliedRecommendation,
  type Area,
  type AreaComparisonResponse,
  type Assessment,
  type DataSource,
  type Dataset,
  type DistrictAssessmentRecord,
  type ForecastRiskResponse,
  type IndicatorObservation,
  type PaginatedResponse,
} from "../services/api";
import { Badge, Button, Card } from "../components/ui";
import { formatRole, ProfileAvatar } from "./ProfileIdentity";
import { AssessmentAnalytics } from "./AssessmentAnalytics";
import { DistrictAssessmentResultCard } from "./DistrictAssessmentWorkspace";
import {
  AdminDataSourcesPage,
  AdminDatasetsPage,
  AdminObservationsPage,
} from "./AdminDataManagement";
import {
  DataClassBadge,
  AssessmentStatusBadge,
  EmptyState,
  ErrorPanel,
  formatAreaType,
  formatCategory,
  formatDate,
  formatNumber,
  formatPercent,
  LoadingPanel,
  PageHeading,
  PriorityBadge,
  Table,
} from "./AppUI";

function useResource<T>(load: () => Promise<T>, dependencies: unknown[] = []) {
  const [state, setState] = useState<
    | { status: "loading" }
    | { status: "error"; error: unknown }
    | { status: "ready"; data: T }
  >({ status: "loading" });
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setState({ status: "loading" });
    load()
      .then((data) => {
        if (active) setState({ status: "ready", data });
      })
      .catch((error: unknown) => {
        if (active) setState({ status: "error", error });
      });
    return () => {
      active = false;
    };
    // Load functions are supplied inline; dependencies define their inputs.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...dependencies, retry]);

  return { state, retry: () => setRetry((current) => current + 1) };
}

function SummaryCard({ label, value, note }: { label: string; value: string; note?: string }) {
  return (
    <Card className="p-5">
      <p className="text-sm text-slate-400">{label}</p>
      <p className="hs-display mt-3 break-words text-2xl font-bold leading-snug text-white sm:text-3xl">{value}</p>
      {note && <p className="mt-2 text-xs text-slate-500">{note}</p>}
    </Card>
  );
}

function areaAssessmentReady(area: Area) {
  if (area.readiness_status === "READY") return true;
  if (area.readiness_status === "NOT_READY") return false;
  return area.assessment_ready === true || area.is_assessment_ready === true;
}

function buildMonotoneSplinePath(
  points: ReadonlyArray<{ x: number; y: number }>,
  minY: number,
  maxY: number,
): string {
  if (points.length === 0) return "";
  if (points.length === 1) return `M ${points[0].x} ${points[0].y}`;
  if (points.length === 2) {
    return `M ${points[0].x} ${points[0].y} L ${points[1].x} ${points[1].y}`;
  }
  const n = points.length;
  const dx: number[] = [];
  const slopes: number[] = [];
  for (let i = 0; i < n - 1; i += 1) {
    const deltaX = Math.max(1e-6, points[i + 1].x - points[i].x);
    dx.push(deltaX);
    slopes.push((points[i + 1].y - points[i].y) / deltaX);
  }
  const tangents = new Array<number>(n).fill(0);
  tangents[0] = slopes[0];
  tangents[n - 1] = slopes[n - 2];
  for (let i = 1; i < n - 1; i += 1) {
    const prev = slopes[i - 1];
    const next = slopes[i];
    if (prev * next <= 0) {
      tangents[i] = 0;
    } else {
      const avg = (prev * dx[i] + next * dx[i - 1]) / (dx[i - 1] + dx[i]);
      tangents[i] = Math.sign(avg) * Math.min(Math.abs(avg), 2 * Math.abs(prev), 2 * Math.abs(next));
    }
  }
  const clampY = (val: number) => Math.max(minY, Math.min(maxY, val));
  const commands: string[] = [`M ${points[0].x.toFixed(2)} ${points[0].y.toFixed(2)}`];
  for (let i = 0; i < n - 1; i += 1) {
    const p0 = points[i];
    const p1 = points[i + 1];
    const h = dx[i];
    const c1x = p0.x + h / 3;
    const c1y = clampY(p0.y + (tangents[i] * h) / 3);
    const c2x = p1.x - h / 3;
    const c2y = clampY(p1.y - (tangents[i + 1] * h) / 3);
    commands.push(
      `C ${c1x.toFixed(2)} ${c1y.toFixed(2)}, ${c2x.toFixed(2)} ${c2y.toFixed(2)}, ${p1.x.toFixed(2)} ${p1.y.toFixed(2)}`,
    );
  }
  return commands.join(" ");
}

export function ActivityChart({ assessments }: { assessments: Assessment[] }) {
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const dayBuckets = new Map<
    string,
    { count: number; scoredCount: number; illustrativeCount: number }
  >();
  for (const assessment of assessments) {
    const date = new Date(assessment.run_at);
    if (Number.isNaN(date.getTime())) continue;
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    const existing = dayBuckets.get(key) ?? {
      count: 0,
      scoredCount: 0,
      illustrativeCount: 0,
    };
    existing.count += 1;
    if (assessment.risk_category !== null) {
      existing.scoredCount += 1;
    }
    if (assessment.data_class === "illustrative_demo") {
      existing.illustrativeCount += 1;
    }
    dayBuckets.set(key, existing);
  }

  const points = [...dayBuckets.entries()]
    .sort(([first], [second]) => first.localeCompare(second))
    .map(([key, bucket]) => {
      const [year, month, day] = key.split("-").map(Number);
      const date = new Date(year, month - 1, day);
      return {
        key,
        shortLabel: date.toLocaleString(undefined, { month: "short", day: "numeric" }),
        fullDate: date.toLocaleDateString(undefined, {
          month: "short",
          day: "numeric",
          year: "numeric",
        }),
        monthLabel: date.toLocaleString(undefined, { month: "short", year: "numeric" }),
        ...bucket,
      };
    });

  const totalCount = points.reduce((sum, point) => sum + point.count, 0);
  const maximum = Math.max(1, ...points.map((point) => point.count));

  if (points.length === 0) {
    return (
      <div className="mt-5">
        <EmptyState
          title="No assessment activity yet"
          detail="This chart appears after assessment records are returned by the backend."
        />
      </div>
    );
  }

  const firstPoint = points[0];
  const latestPoint = points[points.length - 1];
  const dateRangeLabel =
    firstPoint.key === latestPoint.key
      ? firstPoint.fullDate
      : firstPoint.monthLabel === latestPoint.monthLabel
        ? `${firstPoint.shortLabel} – ${latestPoint.fullDate}`
        : `${firstPoint.fullDate} – ${latestPoint.fullDate}`;

  const chart = { width: 580, height: 248, left: 46, right: 24, top: 22, bottom: 44 };
  const plotWidth = chart.width - chart.left - chart.right;
  const plotHeight = chart.height - chart.top - chart.bottom;
  const baselineY = chart.top + plotHeight;
  const tickStep = Math.max(1, Math.ceil(maximum / 4));
  const yTicks = Array.from(
    { length: Math.floor(maximum / tickStep) + 1 },
    (_, index) => index * tickStep,
  );
  if (yTicks[yTicks.length - 1] !== maximum) yTicks.push(maximum);

  const horizontalPadding = points.length > 1 ? Math.min(26, plotWidth * 0.05) : 0;
  const usableWidth = plotWidth - horizontalPadding * 2;
  const pointCoordinates = points.map((point, index) => ({
    ...point,
    index,
    isLatest: index === points.length - 1,
    x:
      chart.left +
      horizontalPadding +
      (points.length === 1 ? usableWidth / 2 : (index / (points.length - 1)) * usableWidth),
    y: baselineY - (point.count / maximum) * plotHeight,
  }));

  const isMultiDate = pointCoordinates.length > 1;
  const linePath = isMultiDate
    ? buildMonotoneSplinePath(pointCoordinates, chart.top, baselineY)
    : "";
  const areaPath = isMultiDate
    ? `${linePath} L ${pointCoordinates[pointCoordinates.length - 1].x.toFixed(2)} ${baselineY.toFixed(2)} L ${pointCoordinates[0].x.toFixed(2)} ${baselineY.toFixed(2)} Z`
    : "";

  const activePoint =
    hoveredIndex !== null && hoveredIndex >= 0 && hoveredIndex < pointCoordinates.length
      ? pointCoordinates[hoveredIndex]
      : null;

  const labelStep =
    pointCoordinates.length > 8 ? Math.ceil(pointCoordinates.length / 6) : 1;

  return (
    <div className="mt-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-lg bg-muted-bg px-2.5 py-1 font-medium text-secondary-text">
            {dateRangeLabel}
          </span>
          <span className="rounded-lg bg-light-blue px-2.5 py-1 font-semibold text-primary">
            {totalCount} persisted {totalCount === 1 ? "assessment" : "assessments"}
          </span>
        </div>
        <span className="text-[11px] font-medium text-muted-text">
          Latest: <strong className="text-primary-text">{latestPoint.shortLabel}</strong> ({latestPoint.count})
        </span>
      </div>

      <div
        className="relative w-full"
        role="img"
        aria-label="Daily assessment counts from persisted assessment timestamps"
        onMouseLeave={() => setHoveredIndex(null)}
      >
        {activePoint && (() => {
          const placeBelow = activePoint.y < 82;
          return (
            <div
              role="status"
              style={{
                left: `${Math.min(82, Math.max(18, (activePoint.x / chart.width) * 100))}%`,
                top: `${((activePoint.y + (placeBelow ? 14 : -12)) / chart.height) * 100}%`,
              }}
              className={`pointer-events-none absolute z-20 w-max max-w-[14rem] -translate-x-1/2 rounded-xl border border-primary-blue/25 bg-card-bg/95 px-3 py-2 text-xs shadow-[0_12px_28px_-6px_rgba(9,95,189,0.22)] backdrop-blur-sm ${
                placeBelow ? "" : "-translate-y-full"
              }`}
            >
              <p className="font-semibold text-primary-text">{activePoint.fullDate}</p>
              <p className="mt-0.5 font-semibold text-primary">
                {activePoint.count} persisted {activePoint.count === 1 ? "assessment" : "assessments"}
              </p>
              <p className="mt-0.5 text-[11px] text-secondary-text">
                {activePoint.scoredCount} scored · {Math.round((activePoint.count / Math.max(1, totalCount)) * 100)}% of total
              </p>
            </div>
          );
        })()}

        <svg
          viewBox={`0 0 ${chart.width} ${chart.height}`}
          className="block h-auto w-full overflow-visible select-none"
        >
          <defs>
            <linearGradient id="assessment-activity-fill" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="#2998F4" stopOpacity="0.28" />
              <stop offset="55%" stopColor="#56B8F5" stopOpacity="0.11" />
              <stop offset="100%" stopColor="#56B8F5" stopOpacity="0.01" />
            </linearGradient>
            <linearGradient id="assessment-activity-line" x1="0" x2="1" y1="0" y2="0">
              <stop offset="0%" stopColor="#2998F4" />
              <stop offset="100%" stopColor="#095FBD" />
            </linearGradient>
            <radialGradient id="assessment-activity-single-glow" cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#2998F4" stopOpacity="0.26" />
              <stop offset="100%" stopColor="#2998F4" stopOpacity="0" />
            </radialGradient>
            <filter id="assessment-active-glow" x="-60%" y="-60%" width="220%" height="220%">
              <feDropShadow dx="0" dy="2" stdDeviation="4" floodColor="#2998F4" floodOpacity="0.45" />
            </filter>
          </defs>

          {yTicks.map((tick) => {
            const y = baselineY - (tick / maximum) * plotHeight;
            return (
              <g key={tick}>
                <line
                  x1={chart.left}
                  x2={chart.width - chart.right}
                  y1={y}
                  y2={y}
                  stroke={tick === 0 ? "#D7E0EB" : "#EDF2F7"}
                  strokeWidth={tick === 0 ? "1.25" : "1"}
                  strokeDasharray={tick === 0 ? undefined : "3 5"}
                />
                <text
                  x={chart.left - 10}
                  y={y + 4}
                  textAnchor="end"
                  fill="#64748B"
                  fontSize="11.5"
                  fontWeight="500"
                >
                  {tick}
                </text>
              </g>
            );
          })}

          {activePoint && (
            <line
              x1={activePoint.x}
              x2={activePoint.x}
              y1={chart.top}
              y2={baselineY}
              stroke="#56B8F5"
              strokeOpacity="0.45"
              strokeWidth="1.25"
              strokeDasharray="3 4"
            />
          )}

          {isMultiDate ? (
            <>
              <path d={areaPath} fill="url(#assessment-activity-fill)" className="hs-activity-area" />
              <path
                d={linePath}
                pathLength={1000}
                fill="none"
                stroke="url(#assessment-activity-line)"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="hs-activity-line"
              />
            </>
          ) : (
            <g className="hs-activity-area">
              <line
                x1={pointCoordinates[0].x}
                x2={pointCoordinates[0].x}
                y1={pointCoordinates[0].y}
                y2={baselineY}
                stroke="#2998F4"
                strokeOpacity="0.24"
                strokeWidth="12"
                strokeLinecap="round"
              />
              <circle
                cx={pointCoordinates[0].x}
                cy={pointCoordinates[0].y}
                r="26"
                fill="url(#assessment-activity-single-glow)"
              />
            </g>
          )}

          {pointCoordinates.map((point) => {
            const isHighlighted = activePoint ? activePoint.index === point.index : point.isLatest;
            const showXLabel =
              point.index === 0 ||
              point.isLatest ||
              point.index % labelStep === 0;
            return (
              <g key={point.key}>
                <title>{`${point.fullDate}: ${point.count} persisted assessment${point.count === 1 ? "" : "s"} (${point.scoredCount} scored)`}</title>
                {point.isLatest && (
                  <circle
                    cx={point.x}
                    cy={point.y}
                    r="11"
                    fill="#2998F4"
                    className="hs-activity-halo pointer-events-none"
                  />
                )}
                <circle
                  cx={point.x}
                  cy={point.y}
                  r={isHighlighted ? 5.75 : 4.25}
                  fill={point.isLatest ? "#2998F4" : "#FFFFFF"}
                  stroke={point.isLatest ? "#095FBD" : "#2998F4"}
                  strokeWidth={point.isLatest ? 2.5 : 2.5}
                  filter={isHighlighted ? "url(#assessment-active-glow)" : undefined}
                  className="pointer-events-none transition-all duration-150"
                />
                <circle
                  cx={point.x}
                  cy={point.y}
                  r="14"
                  fill="transparent"
                  tabIndex={0}
                  role="button"
                  aria-label={`${point.fullDate}: ${point.count} persisted assessment${point.count === 1 ? "" : "s"}, ${point.scoredCount} scored`}
                  className="cursor-pointer outline-none"
                  onMouseEnter={() => setHoveredIndex(point.index)}
                  onFocus={() => setHoveredIndex(point.index)}
                  onBlur={() => setHoveredIndex(null)}
                />
                {showXLabel && (
                  <text
                    x={point.x}
                    y={chart.height - 16}
                    textAnchor="middle"
                    fill={point.isLatest ? "#095FBD" : "#5A6577"}
                    fontSize="11.5"
                    fontWeight={point.isLatest ? "600" : "500"}
                  >
                    {point.shortLabel}
                  </text>
                )}
              </g>
            );
          })}

          <text
            x="13"
            y={chart.top + plotHeight / 2}
            textAnchor="middle"
            fill="#64748B"
            fontSize="11.5"
            fontWeight="500"
            transform={`rotate(-90 13 ${chart.top + plotHeight / 2})`}
          >
            Assessments
          </text>
          <text
            x={chart.left + plotWidth / 2}
            y={chart.height - 1}
            textAnchor="middle"
            fill="#64748B"
            fontSize="11"
          >
            Calendar date
          </text>
        </svg>
      </div>

      <p className="mt-2.5 text-xs text-secondary-text">
        {points.length === 1
          ? "One calendar date of persisted assessment activity is available; no additional dates or trend curves are inferred."
          : `${points.length} calendar dates with persisted assessments are connected chronologically; dates without records are omitted.`}
      </p>
    </div>
  );
}

function RiskDistribution({ assessments }: { assessments: Assessment[] }) {
  const scoredAssessments = assessments.filter(
    (assessment): assessment is Assessment & { risk_category: string } =>
      assessment.risk_category !== null,
  );
  const categories = [...new Set(scoredAssessments.map((item) => item.risk_category))].sort();
  if (categories.length === 0) {
    return (
      <EmptyState
        title="No scored categories yet"
        detail="Risk-category distribution appears when persisted assessments contain categories."
      />
    );
  }
  return (
    <div className="space-y-4">
      {categories.map((category) => {
        const count = scoredAssessments.filter((item) => item.risk_category === category).length;
        const ratio = (count / scoredAssessments.length) * 100;
        return (
          <div key={category}>
            <div className="mb-2 flex justify-between gap-3 text-sm">
              <span className="break-words text-slate-300">{formatCategory(category)}</span>
              <span className="text-slate-500">{count}</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-white/5">
              <div
                className="h-full rounded-full bg-primary-blue"
                style={{ width: `${ratio}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

export function AssessmentRows({ assessments }: { assessments: Assessment[] }) {
  return (
    <Table headers={["Assessment ID", "Location", "Score", "Category", "Data class", "Coverage", "Date", "Actions"]}>
      {assessments.map((item) => (
        <tr key={item.id} className="text-slate-300">
          <td className="px-4 py-3">
            <span className="font-semibold text-primary-text">#{item.id}</span>
            <div className="mt-2"><AssessmentStatusBadge value={item.status} /></div>
          </td>
          <td className="px-4 py-3">{item.area.area_name}, {item.area.city_name}</td>
          <td className="px-4 py-3">{formatNumber(item.score)}</td>
          <td className="max-w-48 break-words px-4 py-3">
            {formatCategory(item.risk_category)}
            {item.category_is_provisional && (
              <span className="mt-2 block text-xs text-amber-200">Provisional</span>
            )}
          </td>
          <td className="px-4 py-3"><DataClassBadge value={item.data_class} /></td>
          <td className="px-4 py-3">{formatPercent(item.data_coverage)}</td>
          <td className="px-4 py-3">{formatDate(item.run_at)}</td>
          <td className="px-4 py-3">
            <a
              className="inline-flex min-h-9 items-center rounded-full px-3 text-xs font-semibold text-primary hover:bg-light-blue focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary"
              href={`/app/assessments/${item.id}`}
              aria-label={`View assessment ${item.id}`}
            >
              View details
            </a>
          </td>
        </tr>
      ))}
    </Table>
  );
}

type DashboardRecommendationRow = AppliedRecommendation & { assessment: Assessment };

export function DashboardActivitySections({
  assessments,
  recommendationRows,
}: {
  assessments: Assessment[];
  recommendationRows: DashboardRecommendationRow[];
}) {
  return (
    <div className="mt-5 grid min-w-0 grid-cols-[minmax(0,1fr)] gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
      <Card className="min-w-0 p-5 sm:p-6">
        <div className="mb-4 flex min-w-0 items-center justify-between gap-4">
          <h2 className="min-w-0 font-semibold text-white">Recent assessments</h2>
          <a href="/app/assessments" className="shrink-0 text-sm text-cyan-200 hover:text-white">View history →</a>
        </div>
        {assessments.length ? (
          <AssessmentRows assessments={assessments.slice(0, 5)} />
        ) : (
          <EmptyState title="No assessments yet" detail="Create an assessment to populate this activity overview." />
        )}
      </Card>
      <Card className="min-w-0 p-5 sm:p-6">
        <div className="mb-4 flex min-w-0 items-center justify-between gap-4">
          <h2 className="min-w-0 font-semibold text-white">Latest recommendations</h2>
          <a href="/app/recommendations" className="shrink-0 text-sm text-cyan-200 hover:text-white">View all →</a>
        </div>
        {recommendationRows.length ? (
          <ul className="min-w-0 space-y-3">
            {recommendationRows.map((item) => (
              <li key={`${item.assessment.id}-${item.id}`} className="min-w-0 rounded-xl border border-white/8 p-4">
                <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
                  <a href={`/app/assessments/${item.assessment.id}`} className="min-w-0 break-words font-medium text-slate-100 hover:text-cyan-100">
                    {item.title ?? item.rule_code ?? "Recommendation"}
                  </a>
                  <PriorityBadge value={item.priority} />
                </div>
                <p className="mt-2 line-clamp-2 break-words text-sm leading-6 text-slate-400">
                  {item.content_snapshot_available
                    ? item.recommendation_text ?? "Snapshot text is unavailable."
                    : "Historical content snapshot unavailable; current rule text is not substituted."}
                </p>
                <p className="mt-2 break-words text-xs text-slate-600">Assessment #{item.assessment.id} · {item.rule_version_applied}</p>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No applied recommendations" detail="Recommendations appear here only when returned on a persisted assessment." />
        )}
      </Card>
    </div>
  );
}

export function ForecastRiskPanel({ forecastRisk }: { forecastRisk: ForecastRiskResponse }) {
  return (
    <Card className="mt-5 min-w-0 p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="font-semibold text-primary-text">
            24 / 48 / 72-hour forecast risk — {forecastRisk.area.name}
          </h2>
          <p className="mt-1 text-sm text-secondary-text">
            Provisional rule-based indicators from persisted hourly forecasts, not AI accuracy or a validated ML model.
          </p>
        </div>
        <Badge variant="neutral">{forecastRisk.classification}</Badge>
      </div>
      {forecastRisk.missing_data && forecastRisk.missing_data_reason && (
        <p
          role="status"
          className="mt-3 rounded-xl border border-warning/20 bg-warning-bg p-3 text-xs leading-5 text-warning-text"
        >
          Missing forecast data: {forecastRisk.missing_data_reason}
        </p>
      )}
      <div className="mt-4 grid gap-3 md:grid-cols-3">
        {forecastRisk.horizons.map((horizon) => (
          <div key={horizon.horizon_hours} className="rounded-xl border border-border-subtle bg-muted-bg p-4">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-primary-text">
                {horizon.horizon_hours} hours
              </span>
              <Badge
                variant={
                  horizon.risk_zone === "RED"
                    ? "red"
                    : horizon.risk_zone === "YELLOW"
                      ? "orange"
                      : horizon.risk_zone === "GREEN"
                        ? "green"
                        : "neutral"
                }
              >
                {horizon.risk_label}
              </Badge>
            </div>
            <p className="mt-3 text-xs leading-5 text-secondary-text">
              Temperature: {horizon.temperature == null ? "Unavailable" : `${horizon.temperature} °C`}
              <br />
              Relative humidity: {horizon.relative_humidity == null ? "Unavailable" : `${horizon.relative_humidity}%`}
            </p>
            <p className="mt-2 text-xs text-secondary-text">
              Data completeness: {horizon.data_completeness_percent}% · Quality: {horizon.data_quality_status}
            </p>
            <p className="mt-1 text-xs text-secondary-text">
              Prediction confidence: {horizon.prediction_confidence.statement}
            </p>
            {horizon.missing_indicators.length > 0 && (
              <p className="mt-2 text-xs text-warning-text">
                Missing indicators: {horizon.missing_indicators.join(", ")}
              </p>
            )}
            {horizon.risk_factors.length > 0 && (
              <p className="mt-2 text-xs leading-5 text-secondary-text">
                {horizon.risk_factors.join(" ")}
              </p>
            )}
          </div>
        ))}
      </div>
      <div className="mt-4 grid gap-2 text-xs text-secondary-text sm:grid-cols-2">
        <span>
          Source:{" "}
          {forecastRisk.source ? (
            forecastRisk.source_url ? (
              <a
                href={forecastRisk.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="text-primary hover:underline"
              >
                {forecastRisk.source}
              </a>
            ) : (
              forecastRisk.source
            )
          ) : (
            "Unavailable"
          )}
        </span>
        <span>Retrieved: {forecastRisk.retrieved_at ? formatDate(forecastRisk.retrieved_at) : "Unavailable"}</span>
      </div>
      {forecastRisk.horizons[0]?.recommendations.length > 0 && (
        <p className="mt-3 text-xs leading-5 text-secondary-text">
          Recommendations: {forecastRisk.horizons[0].recommendations.join(" ")}
        </p>
      )}
    </Card>
  );
}

export function ForecastRiskPage() {
  const forecastRiskResource = useResource(async () => {
    const areaResponse = await getAreaList();
    if (!areaResponse.results.length) return null;
    return getForecastRisk(areaResponse.results[0].id);
  });

  if (forecastRiskResource.state.status === "loading") {
    return (
      <>
        <PageHeading title="Forecast risk" description="Persisted 24/48/72-hour rule-based forecast indicators." />
        <LoadingPanel label="Loading persisted forecast risk…" />
      </>
    );
  }
  if (forecastRiskResource.state.status === "error") {
    return (
      <>
        <PageHeading title="Forecast risk" description="Persisted 24/48/72-hour rule-based forecast indicators." />
        <ErrorPanel error={forecastRiskResource.state.error} retry={forecastRiskResource.retry} />
      </>
    );
  }
  if (!forecastRiskResource.state.data) {
    return (
      <>
        <PageHeading title="Forecast risk" description="Persisted 24/48/72-hour rule-based forecast indicators." />
        <EmptyState title="No configured area available" detail="Configure an active area with coordinates to load forecast risk." />
      </>
    );
  }
  return (
    <>
      <PageHeading title="Forecast risk" description="Persisted 24/48/72-hour rule-based forecast indicators." />
      <ForecastRiskPanel forecastRisk={forecastRiskResource.state.data} />
    </>
  );
}

type GisLayer = "heat_risk" | "population_density" | "children_population" | "elderly_population";

function formatPopulationCompact(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "NO DATA";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return Math.round(value).toLocaleString();
}

function formatDensity(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "NO DATA";
  return `${Math.round(value).toLocaleString()} people/km²`;
}

export function DashboardOverview() {
  const [selectedDistrictId, setSelectedDistrictId] = useState<string | null>(null);
  const [hoveredDistrictId, setHoveredDistrictId] = useState<string | null>(null);
  const [districtSearch, setDistrictSearch] = useState("");
  const [districtHorizon, setDistrictHorizon] = useState<24 | 48 | 72>(24);
  const [gisLayer, setGisLayer] = useState<GisLayer>("heat_risk");
  const [mapZoom, setMapZoom] = useState(1);
  const assessmentsResource = useResource(() => getAllAssessments());
  const citiesResource = useResource(() => getCities());
  const areasResource = useResource(() => getAreaList());
  const sourcesResource = useResource(() => getDataSources(1, 1));
  const datasetsResource = useResource(() => getDatasets(1, 1));
  const observationsResource = useResource(() => getIndicatorObservations(1, 1));
  const dataReadinessResource = useResource(() => getDataReadiness());
  const forecastRiskResource = useResource(async () => {
    const areaResponse = await getAreaList();
    if (!areaResponse.results.length) return null;
    return getForecastRisk(areaResponse.results[0].id);
  });
  const districtRiskResource = useResource(
    () => getDistrictRisk(districtHorizon),
    [districtHorizon],
  );
  const resources = [
    assessmentsResource,
    citiesResource,
    areasResource,
    sourcesResource,
    datasetsResource,
    observationsResource,
    dataReadinessResource,
    forecastRiskResource,
    districtRiskResource,
  ] as const;
  const errorResource = resources.find((resource) => resource.state.status === "error");
  if (errorResource?.state.status === "error") {
    return (
      <>
        <PageHeading title="Overview" description="Live summary from configured HeatShield APIs." />
        <ErrorPanel
          error={errorResource.state.error}
          retry={() => {
            assessmentsResource.retry();
            citiesResource.retry();
            areasResource.retry();
            sourcesResource.retry();
            datasetsResource.retry();
            observationsResource.retry();
            dataReadinessResource.retry();
            forecastRiskResource.retry();
            districtRiskResource.retry();
          }}
        />
      </>
    );
  }
  if (
    assessmentsResource.state.status !== "ready" ||
    citiesResource.state.status !== "ready" ||
    areasResource.state.status !== "ready" ||
    sourcesResource.state.status !== "ready" ||
    datasetsResource.state.status !== "ready" ||
    observationsResource.state.status !== "ready"
    || dataReadinessResource.state.status !== "ready"
    || forecastRiskResource.state.status !== "ready"
    || districtRiskResource.state.status !== "ready"
  ) {
    return <><PageHeading title="Overview" /><LoadingPanel /></>;
  }
  const assessments = assessmentsResource.state.data.results;
  const cities = citiesResource.state.data.results;
  const areas = areasResource.state.data.results;
  const readyAreas = areas.filter(areaAssessmentReady).length;
  const freshAreas = areas.filter((area) => area.freshness_status === "FRESH").length;
  const staleAreas = areas.filter((area) => area.freshness_status === "STALE").length;
  const missingFreshnessAreas = areas.filter(
    (area) => !area.freshness_status || area.freshness_status === "MISSING",
  ).length;
  const otherFreshnessAreas = areas.length - freshAreas - staleAreas - missingFreshnessAreas;
  const supportedAreaCount = cities.reduce(
    (total, city) => total + city.coverage.ready_area_count,
    0,
  );
  const latest = assessments[0];
  const dataReadiness = dataReadinessResource.state.data;
  const forecastRisk =
    forecastRiskResource.state.status === "ready"
      ? forecastRiskResource.state.data
      : null;
  const districtRisk =
    districtRiskResource.state.status === "ready"
      ? districtRiskResource.state.data
      : null;
  const districtProjection = districtRisk
    ? projectDistrictGeoJson(districtRisk.geojson)
    : null;
  const selectedDistrict =
    districtRisk?.districts.find((district) => district.district_id === selectedDistrictId)
    ?? districtRisk?.districts.find((district) => district.district_name === "Meerut")
    ?? districtRisk?.districts[0]
    ?? null;
  const recommendationRows = assessments
    .flatMap((assessment) =>
      assessment.recommendations.map((recommendation) => ({
        ...recommendation,
        assessment,
      })),
    )
    .slice(0, 4);

  return (
    <>
      <PageHeading
        title="Overview"
        description="A current snapshot of persisted assessments and configured locations."
        action={
          <a href="/app/assessments/new" className="inline-flex min-h-11 items-center rounded-full border border-primary-blue/20 bg-gradient-to-r from-primary to-primary-grad-end px-4 text-sm font-bold text-on-primary shadow-[0_8px_20px_-4px_rgba(41,152,244,0.28)]">
            Create assessment
          </a>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <SummaryCard label="Total assessments" value={String(assessmentsResource.state.data.count)} note="Persisted API total" />
        <SummaryCard label="Latest score" value={latest?.score ?? "—"} note={latest ? `Assessment #${latest.id}` : "No assessments returned"} />
        <SummaryCard
          label="Latest category"
          value={formatCategory(latest?.risk_category ?? null)}
          note={latest
            ? latest.category_is_provisional
              ? "Provisional category"
              : latest.status.replaceAll("_", " ")
            : "No latest assessment"}
        />
        <SummaryCard label="Data coverage" value={formatPercent(latest?.data_coverage ?? null)} note="Latest assessment response" />
        <SummaryCard
          label="Supported areas"
          value={String(supportedAreaCount)}
          note={`Across ${cities.length} cities meeting required-data coverage`}
        />
      </div>

      <div className="mt-5 grid min-w-0 gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card className="min-w-0 p-5 sm:p-6">
          <div className="flex items-start justify-between gap-3">
            <div>
              <h2 className="font-semibold text-primary-text">Assessment activity</h2>
              <p className="mt-1 text-xs text-slate-500">Calendar-date counts computed from returned assessment timestamps</p>
            </div>
            <Badge variant="cyan">Persisted records</Badge>
          </div>
          <ActivityChart assessments={assessments} />
        </Card>
        <Card className="min-w-0 p-5 sm:p-6">
          <h2 className="font-semibold text-white">Category distribution</h2>
          <p className="mt-1 text-xs text-slate-500">Provisional categories among assessments with a returned category</p>
          <div className="mt-5">
            <RiskDistribution assessments={assessments} />
          </div>
        </Card>
      </div>

      <DashboardActivitySections
        assessments={assessments}
        recommendationRows={recommendationRows}
      />

      {forecastRisk && <ForecastRiskPanel forecastRisk={forecastRisk} />}

      {districtRisk && (() => {
        const hoveredDistrict = hoveredDistrictId
          ? districtRisk.districts.find((d) => d.district_id === hoveredDistrictId) ?? null
          : null;
        const normalizedSearch = districtSearch.trim().toLowerCase();
        const searchMatches = normalizedSearch
          ? districtRisk.districts.filter((d) =>
              d.district_name.toLowerCase().includes(normalizedSearch),
            )
          : [];
        const availableTemps = districtRisk.districts
          .map((d) => d.temperature)
          .filter((v): v is number => v != null);
        const availableRhs = districtRisk.districts
          .map((d) => d.relative_humidity)
          .filter((v): v is number => v != null);
        const allLowRisk =
          districtRisk.districts.length > 0 &&
          districtRisk.districts.every((d) => d.risk_zone === "GREEN");
        const zoneFill = (zone: string | undefined) =>
          zone === "GREEN"
            ? "#22B573"
            : zone === "YELLOW"
              ? "#F4B740"
              : zone === "ORANGE"
                ? "#F97316"
                : zone === "RED"
                  ? "#EF5B64"
                  : "#CBD5E1";
        const densityFill = (density: number | null | undefined, status?: string) => {
          if (status !== "AVAILABLE" || density == null) return "#CBD5E1";
          if (density >= 1800) return "#1E3A8A";
          if (density >= 1200) return "#2563EB";
          if (density >= 700) return "#60A5FA";
          return "#DBEAFE";
        };
        const childrenFill = (count: number | null | undefined, status?: string) => {
          if (status !== "AVAILABLE" || count == null) return "#CBD5E1";
          if (count >= 1_200_000) return "#115E59";
          if (count >= 900_000) return "#0D9488";
          if (count >= 600_000) return "#5EEAD4";
          return "#CCFBF1";
        };
        const elderlyFill = (count: number | null | undefined, status?: string) => {
          if (status !== "AVAILABLE" || count == null) return "#CBD5E1";
          if (count >= 420_000) return "#4C1D95";
          if (count >= 320_000) return "#7C3AED";
          if (count >= 220_000) return "#C4B5FD";
          return "#EDE9FE";
        };
        const districtFill = (d: (typeof districtRisk.districts)[number] | undefined) => {
          if (!d) return "#CBD5E1";
          if (gisLayer === "population_density") {
            return densityFill(d.demographics?.population_density, d.demographics?.status);
          }
          if (gisLayer === "children_population") {
            return childrenFill(d.demographics?.children_population, d.demographics?.status);
          }
          if (gisLayer === "elderly_population") {
            return elderlyFill(d.demographics?.elderly_population, d.demographics?.status);
          }
          return zoneFill(d.risk_zone);
        };
        const zoneBadgeVariant = (zone: string | undefined): "green" | "orange" | "red" | "neutral" =>
          zone === "GREEN"
            ? "green"
            : zone === "YELLOW" || zone === "ORANGE"
              ? "orange"
              : zone === "RED"
                ? "red"
                : "neutral";
        const viewW = 600 / mapZoom;
        const viewH = 480 / mapZoom;
        const viewX = (600 - viewW) / 2;
        const viewY = (480 - viewH) / 2;
        const demoSummary = districtRisk.demographic_summary;

        return (
          <Card className="mt-5 min-w-0 p-5 sm:p-6">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h2 className="font-semibold text-primary-text">District GIS heatmap</h2>
                <p className="mt-1 text-sm leading-6 text-secondary-text">
                  {districtRisk.districts_with_data_count && districtRisk.districts_with_data_count > 0
                    ? `${districtRisk.districts_with_data_count} of ${districtRisk.district_boundary_count} Uttar Pradesh ADM2 districts have valid spatially sampled grid forecasts (${districtHorizon}h horizon); ${demoSummary?.available_count ?? 0} districts have WorldPop 2025 demographic estimates.`
                    : "Genuine Uttar Pradesh ADM2 polygons are shown. District zones remain grey until sufficient spatially sampled forecast grid data is available."}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex flex-wrap items-center gap-1 rounded-xl border border-border-subtle bg-muted-bg p-1" role="group" aria-label="GIS map layer">
                  {([
                    { id: "heat_risk", label: "Heat Risk" },
                    { id: "population_density", label: "Population Density" },
                    { id: "children_population", label: "Children Population" },
                    { id: "elderly_population", label: "Elderly Population" },
                  ] as const).map((layer) => (
                    <button
                      key={layer.id}
                      type="button"
                      onClick={() => setGisLayer(layer.id)}
                      aria-pressed={gisLayer === layer.id}
                      className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${
                        gisLayer === layer.id
                          ? "bg-primary text-on-primary"
                          : "text-secondary-text hover:text-primary-text"
                      }`}
                    >
                      {layer.label}
                    </button>
                  ))}
                </div>
                <div className="flex flex-wrap items-center gap-1" role="group" aria-label="District forecast horizon">
                  {([24, 48, 72] as const).map((horizon) => (
                    <button
                      key={horizon}
                      type="button"
                      onClick={() => setDistrictHorizon(horizon)}
                      aria-pressed={districtHorizon === horizon}
                      className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                        districtHorizon === horizon
                          ? "bg-primary text-on-primary"
                          : "border border-border-subtle bg-card-bg text-secondary-text hover:text-primary-text"
                      }`}
                    >
                      {horizon}h
                    </button>
                  ))}
                </div>
              </div>
            </div>

            {gisLayer === "heat_risk" && allLowRisk && availableTemps.length > 0 && (
              <p
                role="status"
                className="mt-3 rounded-xl border border-success/20 bg-success-bg p-3 text-xs leading-5 text-success-text"
              >
                All {districtRisk.districts.length} districts fall in the Low (GREEN) heat-risk category for the {districtHorizon}h horizon: coincident afternoon peak temperatures are {Math.min(...availableTemps).toFixed(1)}–{Math.max(...availableTemps).toFixed(1)} °C with {Math.min(...availableRhs).toFixed(1)}–{Math.max(...availableRhs).toFixed(1)}% relative humidity (below the ≥ 32 °C Heat Index / ≥ 33 °C Moderate threshold). Risk categories are not artificially distributed.
              </p>
            )}

            {gisLayer !== "heat_risk" && (
              <p
                role="status"
                className="mt-3 rounded-xl border border-light-blue bg-light-blue/40 p-3 text-xs leading-5 text-primary-text"
              >
                Showing <strong>{gisLayer === "population_density" ? "Human Population Exposure (people/km²)" : gisLayer === "children_population" ? "Children Population (0–14 yrs headcount)" : "Elderly Population (60+ yrs headcount)"}</strong> from WorldPop Global2 R2025A (2025 modelled estimate, ~100m source grid). Population density and age structure are independent of environmental heat-risk classification.
              </p>
            )}

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                {gisLayer === "heat_risk" ? (
                  <>
                    <Badge variant="green">Green — Low</Badge>
                    <Badge variant="orange">Yellow — Moderate</Badge>
                    <Badge variant="orange" className="border-orange-500/40 bg-orange-500/15 text-orange-700">Orange — High</Badge>
                    <Badge variant="red">Red — Extreme</Badge>
                    <Badge variant="neutral">Grey — No valid data</Badge>
                  </>
                ) : gisLayer === "population_density" ? (
                  <>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#DBEAFE] border border-slate-300" /> &lt; 700 /km²</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#60A5FA]" /> 700–1,199 /km²</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#2563EB]" /> 1,200–1,799 /km²</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#1E3A8A]" /> ≥ 1,800 /km²</span>
                    <Badge variant="neutral">Grey — NO DATA</Badge>
                  </>
                ) : gisLayer === "children_population" ? (
                  <>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#CCFBF1] border border-slate-300" /> &lt; 600K</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#5EEAD4]" /> 600K–899K</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#0D9488]" /> 900K–1.19M</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#115E59]" /> ≥ 1.20M</span>
                    <Badge variant="neutral">Grey — NO DATA</Badge>
                  </>
                ) : (
                  <>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#EDE9FE] border border-slate-300" /> &lt; 220K</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#C4B5FD]" /> 220K–319K</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#7C3AED]" /> 320K–419K</span>
                    <span className="inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-card-bg px-3 py-1 text-xs font-semibold text-primary-text"><span className="h-2.5 w-2.5 rounded-full bg-[#4C1D95]" /> ≥ 420K</span>
                    <Badge variant="neutral">Grey — NO DATA</Badge>
                  </>
                )}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <input
                  type="search"
                  value={districtSearch}
                  onChange={(event) => {
                    const value = event.target.value;
                    setDistrictSearch(value);
                    const exact = districtRisk.districts.find(
                      (d) => d.district_name.toLowerCase() === value.trim().toLowerCase(),
                    );
                    if (exact) setSelectedDistrictId(exact.district_id);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && searchMatches.length > 0) {
                      event.preventDefault();
                      setSelectedDistrictId(searchMatches[0].district_id);
                    }
                  }}
                  placeholder="Search district…"
                  aria-label="Search Uttar Pradesh district"
                  className="min-h-9 w-44 rounded-lg border border-border-subtle bg-card-bg px-3 text-xs text-primary-text"
                />
                <div className="flex items-center gap-1" role="group" aria-label="Map zoom controls">
                  <button
                    type="button"
                    onClick={() => setMapZoom((z) => Math.min(3, Number((z + 0.5).toFixed(1))))}
                    aria-label="Zoom in map"
                    className="rounded-lg border border-border-subtle bg-card-bg px-2.5 py-1 text-xs font-semibold text-primary-text"
                  >
                    +
                  </button>
                  <button
                    type="button"
                    onClick={() => setMapZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))}
                    aria-label="Zoom out map"
                    className="rounded-lg border border-border-subtle bg-card-bg px-2.5 py-1 text-xs font-semibold text-primary-text"
                  >
                    −
                  </button>
                  <button
                    type="button"
                    onClick={() => setMapZoom(1)}
                    aria-label="Reset map zoom"
                    className="rounded-lg border border-border-subtle bg-card-bg px-2.5 py-1 text-xs text-secondary-text"
                  >
                    Reset
                  </button>
                </div>
              </div>
            </div>

            {normalizedSearch && searchMatches.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {searchMatches.slice(0, 8).map((match) => (
                  <button
                    key={match.district_id}
                    type="button"
                    onClick={() => {
                      setSelectedDistrictId(match.district_id);
                      setDistrictSearch(match.district_name);
                    }}
                    className={`rounded-full px-2.5 py-0.5 text-xs border ${
                      selectedDistrict?.district_id === match.district_id
                        ? "border-primary bg-light-blue font-semibold text-primary"
                        : "border-border-subtle bg-card-bg text-secondary-text hover:text-primary-text"
                    }`}
                  >
                    {match.district_name}
                  </button>
                ))}
              </div>
            )}

            {districtRisk.district_boundaries_available ? (
              <div className="mt-4 grid min-w-0 gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(18rem,0.6fr)]">
                <div className="relative min-h-[26rem] overflow-hidden rounded-xl border border-border-subtle bg-muted-bg">
                  {hoveredDistrict && (
                    <div
                      role="status"
                      className="pointer-events-none absolute left-3 top-3 z-10 rounded-lg border border-border-subtle bg-card-bg/95 px-3 py-2 text-xs shadow-md"
                    >
                      <p className="font-semibold text-primary-text">{hoveredDistrict.district_name}</p>
                      {gisLayer === "heat_risk" ? (
                        <>
                          <p className="text-secondary-text">
                            {hoveredDistrict.risk_category ?? hoveredDistrict.risk_label} ·{" "}
                            {hoveredDistrict.temperature == null ? "—" : `${hoveredDistrict.temperature} °C`} ·{" "}
                            {hoveredDistrict.relative_humidity == null ? "—" : `${hoveredDistrict.relative_humidity}% RH`}
                          </p>
                          <p className="text-[11px] text-muted-text">
                            Samples: {hoveredDistrict.valid_sample_count ?? 0}/{hoveredDistrict.sample_point_count ?? 0}
                          </p>
                        </>
                      ) : (
                        <p className="text-secondary-text">
                          {hoveredDistrict.demographics?.status === "AVAILABLE"
                            ? gisLayer === "population_density"
                              ? `${formatDensity(hoveredDistrict.demographics.population_density)} · Pop ${formatPopulationCompact(hoveredDistrict.demographics.total_population)}`
                              : gisLayer === "children_population"
                                ? `Children (0–14): ${formatPopulationCompact(hoveredDistrict.demographics.children_population)} (${hoveredDistrict.demographics.children_percentage ?? "—"}%)`
                                : `Elderly (60+): ${formatPopulationCompact(hoveredDistrict.demographics.elderly_population)} (${hoveredDistrict.demographics.elderly_percentage ?? "—"}%)`
                            : "NO DATA (WorldPop 2025)"}
                        </p>
                      )}
                    </div>
                  )}
                  <svg
                    viewBox={`${viewX.toFixed(1)} ${viewY.toFixed(1)} ${viewW.toFixed(1)} ${viewH.toFixed(1)}`}
                    role="img"
                    aria-label={`${districtRisk.district_boundary_count} Uttar Pradesh district boundaries`}
                    className="h-[26rem] w-full"
                    onMouseLeave={() => setHoveredDistrictId(null)}
                  >
                    {districtRisk.geojson.features.map((feature) => {
                      const district = districtRisk.districts.find(
                        (item) => item.district_id === feature.properties.shapeID,
                      );
                      const isSelected = selectedDistrict?.district_id === feature.properties.shapeID;
                      const isMatch =
                        !normalizedSearch ||
                        feature.properties.shapeName.toLowerCase().includes(normalizedSearch);
                      const fill = districtFill(district);
                      return (
                        <g key={feature.properties.shapeID}>
                          {districtFeaturePaths(feature, districtProjection?.bounds ?? null).map((path, index) => (
                            <path
                              key={`${feature.properties.shapeID}-${index}`}
                              d={path}
                              fill={fill}
                              fillOpacity={
                                !isMatch
                                  ? 0.25
                                  : isSelected
                                    ? 0.96
                                    : 0.82
                              }
                              stroke={isSelected ? "#0F172A" : "#FFFFFF"}
                              strokeWidth={isSelected ? 2.4 / mapZoom : 0.8 / mapZoom}
                              className="cursor-pointer outline-none"
                              tabIndex={0}
                              role="button"
                              aria-label={`${feature.properties.shapeName}: ${district?.risk_category ?? district?.risk_label ?? "No valid data"}`}
                              onMouseEnter={() => setHoveredDistrictId(feature.properties.shapeID)}
                              onFocus={() => setHoveredDistrictId(feature.properties.shapeID)}
                              onClick={() => setSelectedDistrictId(feature.properties.shapeID)}
                              onKeyDown={(event) => {
                                if (event.key === "Enter" || event.key === " ") {
                                  event.preventDefault();
                                  setSelectedDistrictId(feature.properties.shapeID);
                                }
                              }}
                            />
                          ))}
                        </g>
                      );
                    })}
                  </svg>
                </div>
                <div className="rounded-xl border border-border-subtle bg-card-bg p-4">
                  <p className="text-xs font-semibold uppercase tracking-wider text-secondary-text">District detail</p>
                  {selectedDistrict ? (
                    <div className="mt-3 space-y-3 text-xs leading-5 text-secondary-text">
                      <div>
                        <h3 className="text-base font-semibold text-primary-text">{selectedDistrict.district_name}</h3>
                        <p className="mt-1 text-[11px] font-semibold uppercase tracking-wider text-muted-text">
                          A. Environmental Heat Hazard
                        </p>
                        <div className="mt-1">
                          <Badge variant={zoneBadgeVariant(selectedDistrict.risk_zone)}>
                            {selectedDistrict.risk_zone} — {selectedDistrict.risk_category ?? selectedDistrict.risk_label}
                          </Badge>
                        </div>
                      </div>
                      <dl className="space-y-1">
                        <div>
                          <dt className="inline font-medium text-primary-text">Temperature: </dt>
                          <dd className="inline">{selectedDistrict.temperature == null ? "Unavailable" : `${selectedDistrict.temperature} °C`}</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Relative humidity: </dt>
                          <dd className="inline">{selectedDistrict.relative_humidity == null ? "Unavailable" : `${selectedDistrict.relative_humidity}%`}</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Heat Index (apparent): </dt>
                          <dd className="inline">{selectedDistrict.heat_index_c == null ? "Unavailable" : `${selectedDistrict.heat_index_c} °C`}</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Heat-risk score: </dt>
                          <dd className="inline">
                            {selectedDistrict.risk_score != null
                              ? `${selectedDistrict.risk_score} / 100 (provisional)`
                              : "Not applicable below 25 °C provisional scoring lower bound"}
                          </dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Risk category: </dt>
                          <dd className="inline">{selectedDistrict.risk_category ?? selectedDistrict.risk_label}</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Forecast timestamp: </dt>
                          <dd className="inline">{selectedDistrict.forecast_timestamp ? formatDate(selectedDistrict.forecast_timestamp) : "Unavailable"}</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Forecast horizon: </dt>
                          <dd className="inline">{selectedDistrict.horizon_hours ?? districtHorizon} hours</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Weather source: </dt>
                          <dd className="inline">{selectedDistrict.source ?? "No district-linked source"}</dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Spatial sample count: </dt>
                          <dd className="inline">
                            {selectedDistrict.sample_point_count
                              ? `${selectedDistrict.valid_sample_count ?? 0}/${selectedDistrict.sample_point_count} interior points (${selectedDistrict.spatial_method ?? "grid"})`
                              : "0/0 (insufficient samples)"}
                          </dd>
                        </div>
                        <div>
                          <dt className="inline font-medium text-primary-text">Data quality: </dt>
                          <dd className="inline">{selectedDistrict.data_quality ?? selectedDistrict.data_status}</dd>
                        </div>
                      </dl>

                      <div className="border-t border-border-subtle pt-3">
                        <p className="text-[11px] font-semibold uppercase tracking-wider text-primary-text">
                          HUMAN VULNERABILITY
                        </p>
                        <p className="mt-0.5 text-[11px] text-muted-text">
                          B. Human Exposure &amp; C. Age-Related Vulnerability (does not alter heat-risk category)
                        </p>
                        {selectedDistrict.demographics?.status === "AVAILABLE" ? (
                          <div className="mt-2 space-y-2.5">
                            <dl className="space-y-1">
                              <div>
                                <dt className="inline font-medium text-primary-text">Total Population: </dt>
                                <dd className="inline">
                                  {formatPopulationCompact(selectedDistrict.demographics.total_population)} (
                                  {selectedDistrict.demographics.total_population != null
                                    ? Math.round(selectedDistrict.demographics.total_population).toLocaleString()
                                    : "NO DATA"}
                                  )
                                </dd>
                              </div>
                              <div>
                                <dt className="inline font-medium text-primary-text">Population Density: </dt>
                                <dd className="inline">{formatDensity(selectedDistrict.demographics.population_density)}</dd>
                              </div>
                              <div>
                                <dt className="inline font-medium text-primary-text">Children (0–14): </dt>
                                <dd className="inline">
                                  {formatPopulationCompact(selectedDistrict.demographics.children_population)} ({selectedDistrict.demographics.children_percentage ?? "—"}%)
                                </dd>
                              </div>
                              <div>
                                <dt className="inline font-medium text-primary-text">Working Age (15–59): </dt>
                                <dd className="inline">
                                  {formatPopulationCompact(selectedDistrict.demographics.working_age_population)} ({selectedDistrict.demographics.working_age_percentage ?? "—"}%)
                                </dd>
                              </div>
                              <div>
                                <dt className="inline font-medium text-primary-text">Elderly (60+): </dt>
                                <dd className="inline">
                                  {formatPopulationCompact(selectedDistrict.demographics.elderly_population)} ({selectedDistrict.demographics.elderly_percentage ?? "—"}%)
                                </dd>
                              </div>
                              <div>
                                <dt className="inline font-medium text-primary-text">Vulnerable-age share (0–14 + 60+): </dt>
                                <dd className="inline font-semibold text-primary-text">
                                  {selectedDistrict.demographics.vulnerable_percentage ?? "—"}%
                                </dd>
                              </div>
                            </dl>

                            <div aria-label="Age-group population distribution" className="space-y-1.5 rounded-lg border border-border-subtle bg-muted-bg p-2.5">
                              <p className="text-[11px] font-medium text-primary-text">Age-group distribution (%)</p>
                              <div className="flex h-3 w-full overflow-hidden rounded-full bg-slate-200" role="img" aria-label={`Children ${selectedDistrict.demographics.children_percentage ?? 0}%, Working age ${selectedDistrict.demographics.working_age_percentage ?? 0}%, Elderly ${selectedDistrict.demographics.elderly_percentage ?? 0}%`}>
                                <div
                                  className="bg-teal-600"
                                  style={{ width: `${selectedDistrict.demographics.children_percentage ?? 0}%` }}
                                  title={`Children (0–14): ${selectedDistrict.demographics.children_percentage ?? 0}%`}
                                />
                                <div
                                  className="bg-blue-600"
                                  style={{ width: `${selectedDistrict.demographics.working_age_percentage ?? 0}%` }}
                                  title={`Working Age (15–59): ${selectedDistrict.demographics.working_age_percentage ?? 0}%`}
                                />
                                <div
                                  className="bg-violet-700"
                                  style={{ width: `${selectedDistrict.demographics.elderly_percentage ?? 0}%` }}
                                  title={`Elderly (60+): ${selectedDistrict.demographics.elderly_percentage ?? 0}%`}
                                />
                              </div>
                              <div className="flex flex-wrap justify-between gap-2 text-[11px]">
                                <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-teal-600" /> 0–14: {selectedDistrict.demographics.children_percentage}%</span>
                                <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-blue-600" /> 15–59: {selectedDistrict.demographics.working_age_percentage}%</span>
                                <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-violet-700" /> 60+: {selectedDistrict.demographics.elderly_percentage}%</span>
                              </div>
                            </div>

                            <div className="rounded-lg border border-border-subtle bg-muted-bg p-2.5 text-[11px] leading-4 text-muted-text">
                              <p>Data source: {selectedDistrict.demographics.source} · Dataset: {selectedDistrict.demographics.dataset}</p>
                              <p>Data year: {selectedDistrict.demographics.data_year} (modelled estimate — not live population counts)</p>
                              <p>Retrieval date: {selectedDistrict.demographics.retrieved_at ? formatDate(selectedDistrict.demographics.retrieved_at) : "Unavailable"}</p>
                              <p>Spatial resolution: {selectedDistrict.demographics.spatial_resolution}</p>
                            </div>
                          </div>
                        ) : (
                          <div className="mt-2 rounded-lg border border-border-subtle bg-muted-bg p-2.5 text-xs">
                            <p className="font-semibold text-primary-text">NO DATA</p>
                            <p className="mt-1 text-[11px] text-muted-text">
                              {selectedDistrict.demographics?.error_message ||
                                "WorldPop Global2 R2025A estimates are not yet persisted for this district."}
                            </p>
                            <p className="mt-1 text-[11px] text-muted-text">
                              Data source: WorldPop · Dataset: Global2 R2025A · Data year: 2025 · Spatial resolution: approximately 100m source grid
                            </p>
                          </div>
                        )}
                      </div>
                    </div>
                  ) : (
                    <p className="mt-3 text-sm text-secondary-text">Select a district.</p>
                  )}
                </div>
              </div>
            ) : (
              <p className="mt-4 text-sm text-secondary-text">{districtRisk.limitations.join(" ")}</p>
            )}
          </Card>
        );
      })()}

      <Card className="mt-5 min-w-0 p-5 sm:p-6">
        <h2 className="font-semibold text-primary-text">Data readiness</h2>
        <p className="mt-1 text-sm text-secondary-text">
          Inventory availability only; these counts do not represent heat-risk scores or validated measurements.
        </p>
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <ReadinessItem
            label="Location coverage"
            value={`${cities.length} supported cities · ${areas.length} configured areas`}
            state={areas.length ? "Records returned" : "No areas returned"}
          >
            <Badge variant="green">{readyAreas} assessment ready</Badge>
            <Badge variant="orange">{areas.length - readyAreas} not ready</Badge>
            <Badge variant="green">{freshAreas} fresh</Badge>
            <Badge variant="orange">{staleAreas} stale</Badge>
            <Badge variant="neutral">{missingFreshnessAreas} missing freshness</Badge>
            {otherFreshnessAreas > 0 && <Badge variant="neutral">{otherFreshnessAreas} other freshness status</Badge>}
          </ReadinessItem>
          <ReadinessItem
            label="Assessment records"
            value={`${assessmentsResource.state.data.count} persisted`}
            state={assessmentsResource.state.data.count ? "Records returned" : "No records returned"}
          >
            <span>{assessments.length} loaded from the paginated assessment API</span>
          </ReadinessItem>
          <ReadinessItem
            label="Data sources"
            value={`${dataReadiness.sources.length} returned · ${dataReadiness.sources.filter((source) => source.status === "APPROVED").length} approved`}
            state={dataReadiness.sources.length ? "Source status from readiness API" : "No sources returned"}
          >
            <span>
              Real indicators with valid stored values:{" "}
              {dataReadiness.available_indicators.length
                ? dataReadiness.available_indicators.join(", ")
                : "none"}
            </span>
            <span>
              Eligible for assessment method:{" "}
              {dataReadiness.assessment_eligible_indicators.length
                ? dataReadiness.assessment_eligible_indicators.join(", ")
                : "none"}
            </span>
            <span>
              Forecast indicators available:{" "}
              {dataReadiness.available_forecast_indicators.length
                ? dataReadiness.available_forecast_indicators.join(", ")
                : "none"}
            </span>
          </ReadinessItem>
          <ReadinessItem
            label="Datasets and observations"
            value={`${datasetsResource.state.data.count} datasets · ${observationsResource.state.data.count} observations`}
            state={observationsResource.state.data.count ? "Observations returned" : "No observations returned"}
          >
            <span>{datasetsResource.state.data.count ? "Datasets configured" : "No datasets returned"}</span>
          </ReadinessItem>
          <ReadinessItem
            label="Latest successful ingestion"
            value={
              dataReadiness.last_successful_ingestion
                ? `${dataReadiness.last_successful_ingestion.source ?? "Provider"} · ${
                    dataReadiness.last_successful_ingestion.completed_at
                      ? formatDate(dataReadiness.last_successful_ingestion.completed_at)
                      : "completion time unavailable"
                  }`
                : "No successful ingestion recorded"
            }
            state={
              dataReadiness.failed_ingestion_run_count
                ? `${dataReadiness.failed_ingestion_run_count} failed runs recorded`
                : dataReadiness.last_successful_ingestion
                  ? dataReadiness.last_successful_ingestion.status === "PARTIAL"
                    ? "Partial provider data persisted"
                    : "Provider data persisted"
                  : "No ingestion history"
            }
          >
            <span>
              Last observation retrieved:{" "}
              {dataReadiness.latest_observation_timestamp
                ? formatDate(dataReadiness.latest_observation_timestamp)
                : "not available"}
            </span>
            <span>
              Required indicators missing:{" "}
              {Object.entries(dataReadiness.missing_indicator_counts)
                .map(([indicator, count]) => `${indicator} (${count} areas)`)
                .join(", ") || "none"}
            </span>
            <span>
              District boundaries:{" "}
              {dataReadiness.geographic_coverage.district_coverage_available
                ? `${dataReadiness.geographic_coverage.district_boundary_count} available`
                : "not available"}
            </span>
            {dataReadiness.latest_failed_ingestion_runs.slice(0, 2).map((run) => (
              <span key={run.id} className="text-warning-text">
                Latest failure — {run.source} / {run.area}:{" "}
                {run.error_code ?? run.message}
              </span>
            ))}
          </ReadinessItem>
        </div>
        <p className="mt-4 text-xs leading-5 text-secondary-text">
          Counts are returned by authenticated, read-only inventory APIs. Illustrative records remain explicitly classified and do not represent verified measurements.
        </p>
      </Card>
    </>
  );
}

function ReadinessItem({
  label,
  value,
  state,
  children,
}: {
  label: string;
  value: string;
  state: string;
  children?: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border-subtle bg-card-bg p-4">
      <p className="text-xs font-medium text-secondary-text">{label}</p>
      <p className="mt-2 text-base font-semibold text-primary-text">{value}</p>
      <Badge className="mt-3" variant={state.startsWith("No ") ? "orange" : "green"}>
        {state}
      </Badge>
      {children && (
        <div className="mt-3 flex flex-wrap gap-2">
          {children}
        </div>
      )}
    </div>
  );
}

export function AssessmentHistoryPage() {
  const [page, setPage] = useState(1);
  const pageSize = 20;
  const resource = useResource(() => getAssessments(page, pageSize), [page]);
  const districtResource = useResource(() => getDistrictAssessments(1, 20), []);
  const [selectedDistrictRun, setSelectedDistrictRun] = useState<DistrictAssessmentRecord | null>(null);

  return (
    <>
      <PageHeading title="Assessment history" description="Browse persisted statewide district assessments and configured area runs." />
      {resource.state.status === "loading" ? (
        <LoadingPanel />
      ) : resource.state.status === "error" ? (
        <ErrorPanel error={resource.state.error} retry={resource.retry} />
      ) : resource.state.data.results.length === 0 ? (
        <EmptyState title="No assessments have been recorded" detail="Create an assessment to begin a persisted history." />
      ) : (
        <>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border-subtle bg-card-bg p-4">
            <p className="text-sm text-secondary-text" aria-live="polite">
              Showing {(page - 1) * pageSize + 1}–
              {Math.min(page * pageSize, resource.state.data.count)} of{" "}
              {resource.state.data.count} configured area assessments
              <span className="ml-2 font-medium text-primary-text">
                Page {page} of {Math.max(1, Math.ceil(resource.state.data.count / pageSize))}
              </span>
            </p>
            <nav aria-label="Assessment history pagination" className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={!resource.state.data.previous}
                onClick={() => setPage((value) => Math.max(1, value - 1))}
                aria-label="Go to previous assessment history page"
              >
                Previous
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={!resource.state.data.next}
                onClick={() => setPage((value) => value + 1)}
                aria-label="Go to next assessment history page"
              >
                Next
              </Button>
            </nav>
          </div>
          <AssessmentRows assessments={resource.state.data.results} />
        </>
      )}

      <Card className="mt-6 min-w-0 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-semibold text-primary-text">Statewide Uttar Pradesh District Assessments</h2>
            <p className="mt-1 text-xs text-secondary-text">
              District-wise heat hazard and WorldPop vulnerability runs persisted across all 75 UP districts.
            </p>
          </div>
          {districtResource.state.status === "ready" && (
            <Badge variant="cyan">{districtResource.state.data.count} total</Badge>
          )}
        </div>
        {districtResource.state.status === "loading" ? (
          <p className="mt-3 text-xs text-secondary-text">Loading district assessments…</p>
        ) : districtResource.state.status === "error" ? (
          <ErrorPanel error={districtResource.state.error} retry={districtResource.retry} />
        ) : districtResource.state.data.results.length === 0 ? (
          <p className="mt-3 text-xs text-secondary-text">No district assessments saved yet. Create one on New assessment.</p>
        ) : (
          <div className="mt-4 space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-border-subtle text-muted-text">
                    <th className="py-2 pr-3">ID</th>
                    <th className="py-2 pr-3">District</th>
                    <th className="py-2 pr-3">Mode</th>
                    <th className="py-2 pr-3">Category</th>
                    <th className="py-2 pr-3">Temp / HI</th>
                    <th className="py-2 pr-3">Data Class</th>
                    <th className="py-2 pr-3">Status</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {districtResource.state.data.results.map((item) => (
                    <tr key={item.id} className="border-b border-border-subtle/70">
                      <td className="py-2 pr-3 font-mono">#{item.id}</td>
                      <td className="py-2 pr-3 font-semibold text-primary-text">{item.district_name}</td>
                      <td className="py-2 pr-3">
                        {item.assessment_mode}
                        {item.horizon_hours ? ` (${item.horizon_hours}h)` : ""}
                        {item.observation_date ? ` (${item.observation_date})` : ""}
                      </td>
                      <td className="py-2 pr-3">
                        {item.environmental_heat_hazard.risk_zone} — {item.environmental_heat_hazard.risk_category}
                      </td>
                      <td className="py-2 pr-3">
                        {item.environmental_heat_hazard.temperature_c ?? "—"} °C /{" "}
                        {item.environmental_heat_hazard.heat_index_c ?? "—"} °C
                      </td>
                      <td className="py-2 pr-3">{item.data_class}</td>
                      <td className="py-2 pr-3">{item.status}</td>
                      <td className="py-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <button
                            type="button"
                            onClick={async () => {
                              const detail = await getDistrictAssessmentDetail(item.id);
                              setSelectedDistrictRun(detail);
                            }}
                            className="rounded-lg border border-primary/30 bg-light-blue px-2.5 py-1 font-semibold text-primary hover:bg-primary hover:text-on-primary"
                          >
                            Inspect
                          </button>
                          <a
                            href={districtAssessmentExportUrl(item.id, "html")}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="rounded-lg border border-border-subtle bg-card-bg px-2 py-1 font-semibold text-secondary-text hover:text-primary-text"
                          >
                            Report
                          </a>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {selectedDistrictRun && (
              <DistrictAssessmentResultCard assessment={selectedDistrictRun} />
            )}
          </div>
        )}
      </Card>
    </>
  );
}

export function AssessmentDetailPage({ id }: { id: string }) {
  const assessmentId = Number(id);
  const resource = useResource(
    () => Number.isInteger(assessmentId) && assessmentId > 0
      ? getAssessmentDetail(assessmentId)
      : Promise.reject(new Error("Assessment ID must be a positive integer.")),
    [id],
  );
  if (resource.state.status === "loading") return <LoadingPanel label="Loading persisted assessment…" />;
  if (resource.state.status === "error") return <><PageHeading title="Assessment details" /><ErrorPanel error={resource.state.error} retry={resource.retry} /></>;
  const assessment = resource.state.data;
  const source =
    assessment.data_class === "illustrative" ? "demo" : "observations";
  return (
    <>
      <PageHeading
        title={`Assessment #${assessment.id}`}
        description={`${assessment.area.area_name}, ${assessment.area.city_name} · ${formatDate(assessment.run_at)}`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <a
              href={assessmentExportUrl(assessment.id, "csv")}
              download={`heatshield-assessment-${assessment.id}.csv`}
              className="inline-flex items-center gap-1.5 rounded-xl border border-white/10 bg-white/5 px-3 py-2 text-xs font-semibold text-slate-200 transition hover:bg-white/10"
            >
              <svg className="h-4 w-4 text-cyan-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
              </svg>
              Export CSV
            </a>
            <a
              href={assessmentExportUrl(assessment.id, "html")}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 rounded-xl border border-cyan-500/40 bg-cyan-500/10 px-3 py-2 text-xs font-semibold text-cyan-200 transition hover:bg-cyan-500/20"
            >
              <svg className="h-4 w-4 text-cyan-300" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
              </svg>
              Print / PDF Report
            </a>
          </div>
        }
      />
      <AssessmentAnalytics assessment={assessment} source={source} />
    </>
  );
}

export function RecommendationsPage() {
  const resource = useResource(() => getAllAssessments());
  if (resource.state.status === "loading") return <LoadingPanel label="Loading applied recommendation snapshots…" />;
  if (resource.state.status === "error") return <><PageHeading title="Applied recommendations" /><ErrorPanel error={resource.state.error} retry={resource.retry} /></>;
  const recommendations: (AppliedRecommendation & { assessment: Assessment })[] =
    resource.state.data.results.flatMap((assessment) =>
      assessment.recommendations.map((item) => ({ ...item, assessment })),
    );
  return (
    <>
      <PageHeading title="Applied recommendations" description="Only recommendation snapshots returned by persisted assessments are shown here. Active rules are configuration, not applied recommendations." />
      <p className="mb-5 text-xs leading-5 text-slate-500">
        Recommendations are public-awareness guidance for this prototype, not medical advice or a substitute for official alerts.
      </p>
      {recommendations.length === 0 ? (
        <EmptyState title="No applied recommendations" detail="No recommendations were returned by the assessment API for the available assessment history." />
      ) : (
        <div className="grid gap-4 xl:grid-cols-2">
          {recommendations.map((item) => (
            <Card key={`${item.assessment.id}-${item.id}`} className="p-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="font-semibold text-white">{item.title ?? item.rule_code ?? "Recommendation"}</h2>
                <PriorityBadge value={item.priority} />
              </div>
              <p className="mt-3 text-sm leading-6 text-slate-300">
                {item.content_snapshot_available
                  ? item.recommendation_text ?? "Snapshot text is unavailable."
                  : "Historical content snapshot unavailable; current rule text is not substituted."}
              </p>
              <p className="mt-3 text-xs leading-5 text-slate-500">Trigger: {item.trigger_explanation}</p>
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-white/8 pt-4 text-xs text-slate-500">
                <span>Assessment #{item.assessment.id} · {item.assessment.area.area_name}</span>
                <span>Rule version {item.rule_version_applied ?? "unavailable"}</span>
                <a className="text-cyan-200 hover:text-white" href={`/app/assessments/${item.assessment.id}`}>Open assessment →</a>
              </div>
            </Card>
          ))}
        </div>
      )}
    </>
  );
}

function projectDistrictGeoJson(
  geojson: { features: Array<{ geometry: { type: "Polygon" | "MultiPolygon"; coordinates: number[][][] | number[][][][] } }> },
) {
  const polygons: number[][][][] = [];
  geojson.features.forEach((feature) => {
    if (feature.geometry.type === "Polygon") {
      polygons.push(feature.geometry.coordinates as number[][][]);
    } else {
      (feature.geometry.coordinates as number[][][][]).forEach((polygon) => polygons.push(polygon));
    }
  });
  const points = polygons.flatMap((polygon) => polygon.flatMap((ring) => ring));
  if (!points.length) return { polygons, bounds: null };
  const longs = points.map((point) => point[0]);
  const lats = points.map((point) => point[1]);
  const bounds = {
    minLon: Math.min(...longs),
    maxLon: Math.max(...longs),
    minLat: Math.min(...lats),
    maxLat: Math.max(...lats),
  };
  return { polygons, bounds };
}

function districtFeaturePaths(
  feature: { geometry: { type: "Polygon" | "MultiPolygon"; coordinates: number[][][] | number[][][][] } },
  bounds: { minLon: number; maxLon: number; minLat: number; maxLat: number } | null,
) {
  if (!bounds) return [];
  const width = 600;
  const height = 480;
  const padding = 18;
  const scaleX = (width - padding * 2) / (bounds.maxLon - bounds.minLon || 1);
  const scaleY = (height - padding * 2) / (bounds.maxLat - bounds.minLat || 1);
  const projectRing = (ring: number[][]) =>
    ring.map((point) => {
      const x = padding + (point[0] - bounds.minLon) * scaleX;
      const y = height - padding - (point[1] - bounds.minLat) * scaleY;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    }).join(" ");

  if (feature.geometry.type === "Polygon") {
    return (feature.geometry.coordinates as number[][][]).map((ring) => `M${projectRing(ring).replaceAll(" ", " L")} Z`);
  }
  return (feature.geometry.coordinates as number[][][][]).flatMap((polygon) =>
    polygon.map((ring) => `M${projectRing(ring).replaceAll(" ", " L")} Z`),
  );
}

export function AreaComparisonPage() {
  const areasResource = useResource(() => getAreaList());
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [comparisonState, setComparisonState] = useState<
    | { status: "idle" }
    | { status: "loading" }
    | { status: "error"; message: string }
    | { status: "ready"; data: AreaComparisonResponse }
  >({ status: "idle" });

  const areas = areasResource.state.status === "ready" ? areasResource.state.data.results : [];

  const handleToggle = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((i) => i !== id) : [...prev, id],
    );
  };

  const handleSelectAll = () => {
    if (selectedIds.length === areas.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(areas.map((a) => a.id));
    }
  };

  const runComparison = async () => {
    if (selectedIds.length < 2) return;
    setComparisonState({ status: "loading" });
    try {
      const data = await compareAreas(selectedIds);
      setComparisonState({ status: "ready", data });
    } catch (err: unknown) {
      setComparisonState({
        status: "error",
        message: err instanceof Error ? err.message : "Comparison request failed.",
      });
    }
  };

  return (
    <>
      <PageHeading
        title="Area Comparison"
        description="Side-by-side multi-area vulnerability comparison and relative ranking. Built on transparent deterministic scoring without synthetic imputation."
      />

      {areasResource.state.status === "loading" ? (
        <LoadingPanel label="Loading areas catalog…" />
      ) : areasResource.state.status === "error" ? (
        <ErrorPanel error={areasResource.state.error} retry={areasResource.retry} />
      ) : areas.length < 2 ? (
        <Card className="p-8 text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-500/10 text-amber-400">
            <svg className="h-6 w-6" fill="none" viewBox="0 0 24 24" stroke="currentColor">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          </div>
          <h2 className="mt-4 text-lg font-semibold text-white">Area Comparison Requires At Least Two Areas</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-slate-400">
            Currently, {areas.length} verified area ({areas[0]?.area_name ?? "None"}) is active in the catalog.
            Once additional verified cities or wards are configured in the database, multi-area relative comparisons will activate here.
          </p>
          <div className="mt-6 flex justify-center gap-3">
            <a href="/app/locations" className="rounded-xl border border-white/10 px-4 py-2 text-xs font-semibold text-slate-300 hover:bg-white/5">
              View Locations Catalog
            </a>
            <a href="/app/assessments/new" className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400">
              Run Single Area Assessment
            </a>
          </div>
        </Card>
      ) : (
        <div className="space-y-6">
          <Card className="p-5 sm:p-6">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h3 className="font-semibold text-white">Select Areas to Compare</h3>
                <p className="mt-1 text-xs text-slate-400">Choose two or more analysis units for side-by-side evaluation</p>
              </div>
              <div className="flex items-center gap-2">
                <Button variant="secondary" size="sm" onClick={handleSelectAll}>
                  {selectedIds.length === areas.length ? "Deselect All" : "Select All"}
                </Button>
                <Button
                  variant="primary"
                  size="sm"
                  disabled={selectedIds.length < 2 || comparisonState.status === "loading"}
                  onClick={runComparison}
                >
                  {comparisonState.status === "loading" ? "Comparing…" : `Compare ${selectedIds.length} Areas`}
                </Button>
              </div>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
              {areas.map((area) => {
                const isChecked = selectedIds.includes(area.id);
                return (
                  <label
                    key={area.id}
                    className={`flex cursor-pointer items-center justify-between gap-3 rounded-xl border p-3 transition-colors ${
                      isChecked
                        ? "border-cyan-500/50 bg-cyan-500/10 text-white"
                        : "border-white/10 bg-white/[0.02] text-slate-300 hover:bg-white/[0.04]"
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => handleToggle(area.id)}
                        className="h-4 w-4 rounded border-white/20 bg-slate-900 text-cyan-500"
                      />
                      <div>
                        <span className="block text-sm font-medium">{area.area_name}</span>
                        <span className="text-xs text-slate-400">{area.city.name} ({formatAreaType(area.area_type)})</span>
                      </div>
                    </div>
                    {areaAssessmentReady(area) ? (
                      <Badge variant="green">READY</Badge>
                    ) : (
                      <Badge variant="orange">NOT READY</Badge>
                    )}
                  </label>
                );
              })}
            </div>
          </Card>

          {comparisonState.status === "loading" && <LoadingPanel label="Computing multi-area comparative analysis…" />}

          {comparisonState.status === "error" && <ErrorPanel error={comparisonState.message} retry={runComparison} />}

          {comparisonState.status === "ready" && (
            <div className="space-y-6">
              {comparisonState.data.vulnerability_ranking.length > 0 && (
                <Card className="p-5 sm:p-6">
                  <h3 className="mb-4 font-semibold text-white">Relative Vulnerability Ranking</h3>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {comparisonState.data.vulnerability_ranking.map((item) => (
                      <div
                        key={item.area_id}
                        className="flex items-center justify-between rounded-xl border border-white/10 bg-white/[0.02] p-4"
                      >
                        <div className="flex items-center gap-3">
                          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-500/20 text-xs font-bold text-cyan-300">
                            #{item.rank}
                          </span>
                          <div>
                            <p className="font-semibold text-white">{item.area_name}</p>
                            <p className="text-xs text-slate-400">Score: {item.score ?? "—"}</p>
                          </div>
                        </div>
                        <Badge variant={item.score ? "orange" : "neutral"}>
                          {item.risk_category?.replace("_", " ") ?? "UNSCORED"}
                        </Badge>
                      </div>
                    ))}
                  </div>
                </Card>
              )}

              <div className="grid gap-6 md:grid-cols-2">
                {comparisonState.data.results.map(({ area, latest_assessment }) => (
                  <Card key={area.id} className="p-5 sm:p-6">
                    <div className="flex items-start justify-between gap-3 border-b border-white/10 pb-4">
                      <div>
                        <h4 className="text-lg font-bold text-white">{area.area_name}</h4>
                        <p className="text-xs text-slate-400">{area.city.name}, {area.city.state_name}</p>
                      </div>
                      <Badge variant="cyan">{formatAreaType(area.area_type).toUpperCase()}</Badge>
                    </div>

                    <div className="mt-4 space-y-3 text-xs">
                      <div className="flex justify-between">
                        <span className="text-slate-400">Readiness Status</span>
                        <span className={area.assessment_ready ? "font-semibold text-emerald-400" : "font-semibold text-amber-400"}>
                          {area.readiness_status || "NOT_READY"}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Coordinates</span>
                        <span className="font-mono text-slate-300">
                          {area.latitude && area.longitude ? `${Number(area.latitude).toFixed(4)}, ${Number(area.longitude).toFixed(4)}` : "None"}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Latest Vulnerability Score</span>
                        <span className="font-bold text-white">
                          {latest_assessment?.score ?? "No scored assessment"}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Risk Category</span>
                        <span className="text-cyan-300">
                          {latest_assessment?.risk_category?.replace("_", " ") ?? "—"}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-slate-400">Data Coverage</span>
                        <span className="text-slate-300">
                          {latest_assessment?.data_coverage ? `${latest_assessment.data_coverage}%` : "—"}
                        </span>
                      </div>
                    </div>
                  </Card>
                ))}
              </div>

              <div className="rounded-xl border border-white/10 bg-white/[0.02] p-4 text-xs text-slate-400">
                <strong className="text-slate-300">Comparative Policy Notice: </strong>
                {comparisonState.data.caveats}
              </div>
            </div>
          )}
        </div>
      )}
    </>
  );
}

function PaginatedInventoryPage<T>({
  title,
  description,
  emptyTitle,
  emptyDetail,
  headers,
  load,
  renderRows,
}: {
  title: string;
  description: string;
  emptyTitle: string;
  emptyDetail: string;
  headers: string[];
  load: (page: number) => Promise<PaginatedResponse<T>>;
  renderRows: (items: T[]) => ReactNode;
}) {
  const [page, setPage] = useState(1);
  const resource = useResource(() => load(page), [page]);

  return (
    <>
      <PageHeading title={title} description={description} />
      {resource.state.status === "loading" ? (
        <LoadingPanel />
      ) : resource.state.status === "error" ? (
        <ErrorPanel error={resource.state.error} retry={resource.retry} />
      ) : resource.state.data.results.length === 0 ? (
        <EmptyState title={emptyTitle} detail={emptyDetail} />
      ) : (
        <>
          <p className="mb-3 text-sm text-slate-500">
            {resource.state.data.count} records · page {page}
          </p>
          <Table headers={headers}>{renderRows(resource.state.data.results)}</Table>
          <div className="mt-5 flex justify-end gap-3">
            <Button
              variant="secondary"
              disabled={!resource.state.data.previous}
              onClick={() => setPage((value) => Math.max(1, value - 1))}
            >
              Previous
            </Button>
            <Button
              variant="secondary"
              disabled={!resource.state.data.next}
              onClick={() => setPage((value) => value + 1)}
            >
              Next
            </Button>
          </div>
        </>
      )}
    </>
  );
}

export function DataSourcesPage() {
  const { state } = useAuth();
  if (state.status === "ready" && state.user && ["staff", "superuser"].includes(state.user.role)) {
    return <AdminDataSourcesPage />;
  }
  return (
    <PaginatedInventoryPage<DataSource>
      title="Data sources"
      description="Approved environmental data providers and the number of active datasets available from each."
      emptyTitle="No data sources are configured"
      emptyDetail="No source records were returned. A source must be registered before datasets can be associated with it."
      headers={["Source", "Owner", "Approval status", "Active datasets", "Created"]}
      load={(page) => getDataSources(page)}
      renderRows={(sources) => sources.map((source) => (
        <tr key={source.id} className="text-slate-300">
          <td className="px-4 py-3 font-medium text-white">{source.source_name}</td>
          <td className="px-4 py-3">{source.owner_name}</td>
          <td className="px-4 py-3">
            <Badge variant={source.approval_status.toLowerCase() === "approved" ? "green" : source.approval_status.toLowerCase() === "rejected" ? "red" : "orange"}>
              {source.approval_status.replaceAll("_", " ")}
            </Badge>
          </td>
          <td className="px-4 py-3">{source.dataset_count}</td>
          <td className="px-4 py-3">{formatDate(source.created_at)}</td>
        </tr>
      ))}
    />
  );
}

export function DatasetsPage() {
  const { state } = useAuth();
  if (state.status === "ready" && state.user && ["staff", "superuser"].includes(state.user.role)) {
    return <AdminDatasetsPage />;
  }
  return (
    <PaginatedInventoryPage<Dataset>
      title="Datasets"
      description="Read-only catalog of active datasets linked to approved sources. Illustrative datasets are not measured weather."
      emptyTitle="No datasets are configured"
      emptyDetail="No dataset records were returned. The dashboard does not invent sources, coverage or measurements."
      headers={["Dataset", "Source", "Data class", "Resolution", "Coverage", "State"]}
      load={(page) => getDatasets(page)}
      renderRows={(datasets) => datasets.map((dataset) => (
        <tr key={dataset.id} className="text-slate-300">
          <td className="px-4 py-3 font-medium text-white">
            {dataset.dataset_name}
            <p className="mt-1 text-xs text-slate-500">Retrieved {formatDate(dataset.retrieved_at)}</p>
          </td>
          <td className="px-4 py-3">{dataset.source_name}</td>
          <td className="px-4 py-3"><DataClassBadge value={dataset.data_class} /></td>
          <td className="px-4 py-3">{dataset.spatial_resolution}</td>
          <td className="px-4 py-3">
            {dataset.coverage_start ?? "Unspecified"} – {dataset.coverage_end ?? "unspecified"}
          </td>
          <td className="px-4 py-3">
            <Badge variant={dataset.is_active ? "green" : "neutral"}>
              {dataset.is_active ? "Active" : "Inactive"}
            </Badge>
          </td>
        </tr>
      ))}
    />
  );
}

export function ObservationsPage() {
  const { state } = useAuth();
  if (state.status === "ready" && state.user && ["staff", "superuser"].includes(state.user.role)) {
    return <AdminObservationsPage />;
  }
  return (
    <PaginatedInventoryPage<IndicatorObservation>
      title="Indicator observations"
      description="Stored observation records returned by approved, active datasets. Missing values are not treated as zero."
      emptyTitle="No verified observations are currently available."
      emptyDetail="No stored observation records were returned. Illustrative provider samples are displayed only in the assessment workflow and are not stored observations."
      headers={["Indicator", "Location", "Dataset", "Value", "Period", "Quality"]}
      load={(page) => getIndicatorObservations(page)}
      renderRows={(observations) => observations.map((observation) => (
        <tr key={observation.id} className="text-slate-300">
          <td className="px-4 py-3 font-medium text-white">
            {observation.indicator_code}
            <div className="mt-2"><DataClassBadge value={observation.data_class} /></div>
          </td>
          <td className="px-4 py-3">{observation.area_name}, {observation.city_name}</td>
          <td className="px-4 py-3">{observation.dataset_name}</td>
          <td className="px-4 py-3">
            {observation.raw_value_numeric ?? observation.raw_value_text ?? "Missing"}
            {observation.raw_unit ? ` ${observation.raw_unit}` : ""}
          </td>
          <td className="px-4 py-3">
            {observation.period_start} – {observation.period_end}
          </td>
          <td className="px-4 py-3">
            <Badge variant={observation.quality_status === "VALID" ? "green" : "orange"}>
              {observation.quality_status.replaceAll("_", " ")}
            </Badge>
          </td>
        </tr>
      ))}
    />
  );
}

export function ProfilePage() {
  const { state, logout } = useAuth();
  const [signingOut, setSigningOut] = useState(false);
  const [logoutError, setLogoutError] = useState<string | null>(null);
  const userAssessments = useResource(() => getAssessments(1, 5));
  if (state.status !== "ready" || !state.user) {
    return <LoadingPanel label="Loading authenticated profile…" />;
  }
  const user = state.user;

  async function signOut() {
    setSigningOut(true);
    setLogoutError(null);
    try {
      await logout();
      window.location.replace("/");
    } catch (error) {
      setLogoutError(
        error instanceof Error ? error.message : "Could not sign out.",
      );
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <>
      <PageHeading
        title="Profile"
        description="Your account details and recent activity."
      />

      <Card className="p-6 sm:p-8 lg:p-10">
        <div className="flex flex-col gap-6 sm:flex-row sm:items-center sm:gap-8">
          <ProfileAvatar user={user} size="lg" />
          <div className="min-w-0 flex-1">
            <p className="hs-eyebrow">Account overview</p>
            <h2 className="hs-display mt-2 break-words text-3xl font-bold text-primary-text sm:text-4xl">
              {user.username}
            </h2>
            <p className="mt-2 break-all text-sm text-secondary-text sm:text-base">
              {user.email || "Email not provided"}
            </p>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <Badge variant="cyan">{formatRole(user.role)}</Badge>
            </div>
          </div>
        </div>
      </Card>

      <div className="mt-5 grid items-stretch gap-5 xl:grid-cols-2">
        <Card className="p-5 sm:p-7">
          <SectionTitle icon="identity" title="Account information" />
          <dl className="mt-6 grid gap-3 sm:grid-cols-2">
            <ProfileInfo label="Username" value={user.username} />
            <ProfileInfo label="Email address" value={user.email || "Not provided"} />
            <ProfileInfo label="Account role" value={formatRole(user.role)} />
          </dl>
        </Card>

        <Card className="p-5 sm:p-7">
          <SectionTitle icon="activity" title="Recent activity" />
          {userAssessments.state.status === "loading" ? (
            <div className="mt-6">
              <LoadingPanel label="Loading account assessment summary…" />
            </div>
          ) : userAssessments.state.status === "error" ? (
            <div className="mt-6">
              <ErrorPanel error={userAssessments.state.error} retry={userAssessments.retry} />
            </div>
          ) : (
            <div className="mt-6 space-y-4">
              <div className="flex items-start justify-between gap-4 rounded-xl border border-border-subtle bg-muted-bg p-4 sm:p-5">
                <div className="flex items-start gap-4">
                  <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-light-blue text-primary">
                    <ProfilePageIcon name="activity" />
                  </span>
                  <div>
                    <p className="font-semibold text-primary-text">
                      {userAssessments.state.data.count} persisted assessment
                      {userAssessments.state.data.count === 1 ? "" : "s"}
                    </p>
                    <p className="mt-1 text-sm leading-6 text-secondary-text">
                      Records available to the current account.
                    </p>
                  </div>
                </div>
                <a
                  href="/app/assessments"
                  className="shrink-0 text-xs font-semibold text-primary hover:underline"
                >
                  View history →
                </a>
              </div>
              {userAssessments.state.data.results.length > 0 && (
                <ul className="space-y-2">
                  {userAssessments.state.data.results.slice(0, 3).map((item) => (
                    <li
                      key={item.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border-subtle px-4 py-2.5 text-sm"
                    >
                      <a
                        href={`/app/assessments/${item.id}`}
                        className="font-medium text-primary hover:underline"
                      >
                        Assessment #{item.id} · {item.area.area_name}
                      </a>
                      <span className="text-xs text-secondary-text">
                        {item.status.replaceAll("_", " ")} · {formatDate(item.run_at)}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
              {userAssessments.state.data.results.length === 0 && (
                <EmptyState
                  title="No recent assessments"
                  detail="Assessment activity appears here when records are available to this account."
                />
              )}
            </div>
          )}
        </Card>
      </div>

      <Card className="mt-5 p-5 sm:p-7">
        <SectionTitle icon="actions" title="Account actions" />
        <div className="mt-5 flex flex-wrap gap-3">
          <a
            href="/app"
            className="flex min-h-12 items-center justify-between gap-3 rounded-full border border-border-subtle bg-muted-bg px-5 text-sm font-semibold text-primary-text transition-colors hover:bg-light-blue"
          >
            Return to dashboard
            <ProfilePageIcon name="arrow" />
          </a>
          <button
            type="button"
            disabled={signingOut}
            onClick={() => void signOut()}
            className="flex min-h-12 items-center justify-between gap-3 rounded-full border border-danger/20 bg-danger-bg px-5 text-left text-sm font-semibold text-danger-text transition-colors hover:bg-danger-bg disabled:cursor-not-allowed disabled:opacity-60"
          >
            {signingOut ? "Signing out…" : "Sign out"}
            <ProfilePageIcon name="signout" />
          </button>
        </div>
        {logoutError && (
          <p role="alert" className="mt-3 text-sm leading-5 text-danger-text">
            {logoutError}
          </p>
        )}
      </Card>
    </>
  );
}

function ProfileInfo({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0 rounded-xl border border-border-subtle bg-muted-bg p-4">
      <dt className="text-xs font-medium uppercase tracking-wide text-secondary-text">{label}</dt>
      <dd className="mt-2 break-words text-sm font-semibold text-primary-text">{value}</dd>
    </div>
  );
}

function SectionTitle({
  icon,
  title,
}: {
  icon: "identity" | "activity" | "actions";
  title: string;
}) {
  return (
    <div className="flex items-start gap-3">
      <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl border border-border-subtle bg-light-blue text-primary">
        <ProfilePageIcon name={icon} />
      </span>
      <div>
        <h3 className="font-semibold text-primary-text">{title}</h3>
      </div>
    </div>
  );
}

function ProfilePageIcon({
  name,
}: {
  name: "identity" | "activity" | "actions" | "arrow" | "signout";
}) {
  const icons = {
    identity: <><circle cx="12" cy="8" r="3" /><path d="M5.5 19a6.5 6.5 0 0 1 13 0" /></>,
    activity: <><path d="M3 12h4l2.2-6 4.1 12 2.2-6H21" /></>,
    actions: <><circle cx="12" cy="12" r="8" /><path d="M12 8v8M8 12h8" /></>,
    arrow: <><path d="M5 12h14M13 6l6 6-6 6" /></>,
    signout: <><path d="M10 5H5v14h5" /><path d="M14 8l4 4-4 4M18 12H9" /></>,
  };
  return (
    <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" className="h-5 w-5">
      <g stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round">
        {icons[name]}
      </g>
    </svg>
  );
}
