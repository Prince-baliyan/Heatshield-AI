import { useEffect, useState } from "react";
import { useAuth } from "../auth/AuthContext";
import {
  ApiError,
  createDistrictAssessment,
  districtAssessmentExportUrl,
  getCsrfToken,
  getDistrictAssessmentDetail,
  getDistrictAssessmentMeta,
  getDistrictAssessmentPreview,
  getDistrictAssessments,
  type DistrictAssessmentMetaResponse,
  type DistrictAssessmentPreviewResponse,
  type DistrictAssessmentRecord,
} from "../services/api";
import { Badge, Button, Card } from "../components/ui";
import { EmptyState, ErrorPanel, formatDate, LoadingPanel } from "./AppUI";

function formatCompactPop(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "Unavailable";
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2)}M`;
  if (value >= 1_000) return `${(value / 1_000).toFixed(1)}K`;
  return Math.round(value).toLocaleString();
}

function zoneBadgeVariant(zone: string | undefined): "green" | "orange" | "red" | "neutral" {
  if (zone === "GREEN") return "green";
  if (zone === "YELLOW" || zone === "ORANGE") return "orange";
  if (zone === "RED") return "red";
  return "neutral";
}

function defaultHistoricalDate(): string {
  const d = new Date();
  d.setDate(d.getDate() - 2);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function DistrictAssessmentResultCard({
  assessment,
}: {
  assessment: DistrictAssessmentRecord;
}) {
  const hz = assessment.environmental_heat_hazard;
  const hv = assessment.human_vulnerability;
  const isInsufficient = assessment.status === "INSUFFICIENT_DATA";
  const readinessBlocker =
    typeof assessment.readiness_details?.blocker === "string"
      ? assessment.readiness_details.blocker
      : null;

  return (
    <Card className="p-5 sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-subtle pb-4">
        <div className="min-w-0">
          <p className="text-xs font-semibold uppercase tracking-wider text-muted-text">
            Saved District Assessment #{assessment.id} · {assessment.state_name}
          </p>
          <h3 className="hs-display mt-1 text-2xl font-bold text-primary-text">
            {assessment.district_name} District
          </h3>
          <p className="mt-1 break-words font-mono text-xs text-secondary-text">
            ADM2 ID: {assessment.district_id} · Mode: {assessment.assessment_mode}
            {assessment.horizon_hours ? ` (${assessment.horizon_hours}h)` : ""}
            {assessment.observation_date ? ` (${assessment.observation_date})` : ""} · Run:{" "}
            {formatDate(assessment.run_at)}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant={assessment.status === "SCORED" ? "green" : "orange"}>
            {assessment.status}
          </Badge>
          <Badge variant="cyan">{assessment.data_class.replaceAll("_", " ")}</Badge>
          <Badge variant={zoneBadgeVariant(hz.risk_zone)}>
            {hz.risk_zone} — {hz.risk_category}
          </Badge>
          <a
            href={districtAssessmentExportUrl(assessment.id, "csv")}
            download={`heatshield-district-assessment-${assessment.id}.csv`}
            className="rounded-lg border border-border-subtle bg-card-bg px-2.5 py-1 text-xs font-semibold text-primary-text hover:bg-muted-bg"
          >
            Export CSV
          </a>
          <a
            href={districtAssessmentExportUrl(assessment.id, "html")}
            target="_blank"
            rel="noopener noreferrer"
            className="rounded-lg border border-primary/30 bg-light-blue px-2.5 py-1 text-xs font-semibold text-primary hover:bg-primary hover:text-on-primary"
          >
            Print / PDF Report
          </a>
        </div>
      </div>

      {isInsufficient && (
        <div
          role="status"
          className="mt-4 rounded-xl border border-warning/25 bg-warning-bg p-4 text-xs leading-5 text-warning-text"
        >
          <p className="font-semibold">
            Assessment status: INSUFFICIENT_DATA — no risk score or category was fabricated.
          </p>
          {readinessBlocker && <p className="mt-1">{readinessBlocker}</p>}
        </div>
      )}

      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <div className="min-w-0 rounded-xl border border-border-subtle bg-muted-bg p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary-text">
              A. Environmental Heat Hazard
            </p>
            <Badge variant={zoneBadgeVariant(hz.risk_zone)}>{hz.risk_category}</Badge>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-2">
            <div className="rounded-lg bg-card-bg p-3">
              <span className="block text-[11px] text-muted-text">Temperature</span>
              <span className="mt-0.5 block text-base font-bold text-primary-text">
                {hz.temperature_c != null ? `${hz.temperature_c.toFixed(1)} °C` : "Unavailable"}
              </span>
            </div>
            <div className="rounded-lg bg-card-bg p-3">
              <span className="block text-[11px] text-muted-text">Apparent Temperature</span>
              <span className="mt-0.5 block text-base font-bold text-primary-text">
                {hz.apparent_temperature_c != null
                  ? `${hz.apparent_temperature_c.toFixed(1)} °C`
                  : "Unavailable"}
              </span>
            </div>
            <div className="rounded-lg bg-card-bg p-3">
              <span className="block text-[11px] text-muted-text">Relative Humidity</span>
              <span className="mt-0.5 block text-base font-bold text-primary-text">
                {hz.relative_humidity_percent != null
                  ? `${hz.relative_humidity_percent.toFixed(1)}%`
                  : "Unavailable"}
              </span>
            </div>
            <div className="rounded-lg bg-card-bg p-3">
              <span className="block text-[11px] text-muted-text">Wind Speed</span>
              <span className="mt-0.5 block text-base font-bold text-primary-text">
                {hz.wind_speed_kmh != null ? `${hz.wind_speed_kmh.toFixed(1)} km/h` : "Unavailable"}
              </span>
            </div>
            <div className="rounded-lg bg-card-bg p-3">
              <span className="block text-[11px] text-muted-text">Heat Index (NWS)</span>
              <span className="mt-0.5 block text-base font-bold text-primary-text">
                {hz.heat_index_c != null ? `${hz.heat_index_c.toFixed(1)} °C` : "Unavailable"}
              </span>
            </div>
            <div className="rounded-lg bg-card-bg p-3">
              <span className="block text-[11px] text-muted-text">Coverage &amp; Quality</span>
              <span className="mt-0.5 block text-sm font-semibold text-primary-text">
                {assessment.data_coverage != null ? `${assessment.data_coverage}%` : "0%"} ·{" "}
                {assessment.data_quality}
              </span>
            </div>
          </div>
          <dl className="mt-3 space-y-1 text-[11px] text-secondary-text">
            <div>
              <dt className="inline font-medium text-primary-text">Source: </dt>
              <dd className="inline break-words">{hz.weather_source || "Unavailable"}</dd>
            </div>
            <div>
              <dt className="inline font-medium text-primary-text">Weather timestamp: </dt>
              <dd className="inline">
                {hz.weather_timestamp ? formatDate(hz.weather_timestamp) : "Unavailable"}
              </dd>
            </div>
            <div>
              <dt className="inline font-medium text-primary-text">Retrieved: </dt>
              <dd className="inline">
                {hz.weather_retrieved_at ? formatDate(hz.weather_retrieved_at) : "Unavailable"}
              </dd>
            </div>
            <div>
              <dt className="inline font-medium text-primary-text">Spatial method: </dt>
              <dd className="inline break-words">
                {hz.spatial_method || "—"} ({hz.valid_sample_count}/{hz.sample_point_count} points) ·{" "}
                {assessment.method_version}
              </dd>
            </div>
          </dl>
        </div>

        <div className="min-w-0 rounded-xl border border-border-subtle bg-muted-bg p-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-xs font-semibold uppercase tracking-wider text-primary-text">
              B &amp; C. Population &amp; Age Vulnerability
            </p>
            <Badge variant={hv.status === "AVAILABLE" ? "green" : "neutral"}>{hv.status}</Badge>
          </div>
          {hv.status === "AVAILABLE" ? (
            <>
              <div className="mt-3 grid grid-cols-1 gap-2.5 text-xs sm:grid-cols-2">
                <div className="rounded-lg bg-card-bg p-3">
                  <span className="block text-[11px] text-muted-text">Total Population</span>
                  <span className="mt-0.5 block text-base font-bold text-primary-text">
                    {formatCompactPop(hv.total_population)}
                  </span>
                </div>
                <div className="rounded-lg bg-card-bg p-3">
                  <span className="block text-[11px] text-muted-text">Population Density</span>
                  <span className="mt-0.5 block text-base font-bold text-primary-text">
                    {hv.population_density != null
                      ? `${Math.round(hv.population_density).toLocaleString()} /km²`
                      : "NO DATA"}
                  </span>
                </div>
                <div className="rounded-lg bg-card-bg p-3">
                  <span className="block text-[11px] text-muted-text">Children (0–14)</span>
                  <span className="mt-0.5 block font-semibold text-primary-text">
                    {formatCompactPop(hv.children_population)} ({hv.children_percentage ?? "—"}%)
                  </span>
                </div>
                <div className="rounded-lg bg-card-bg p-3">
                  <span className="block text-[11px] text-muted-text">Working Age (15–59)</span>
                  <span className="mt-0.5 block font-semibold text-primary-text">
                    {formatCompactPop(hv.working_age_population)} ({hv.working_age_percentage ?? "—"}%)
                  </span>
                </div>
                <div className="rounded-lg bg-card-bg p-3 sm:col-span-2">
                  <span className="block text-[11px] text-muted-text">Elderly (60+) &amp; Total Vulnerable Share</span>
                  <span className="mt-0.5 block font-semibold text-primary-text">
                    {formatCompactPop(hv.elderly_population)} ({hv.elderly_percentage ?? "—"}%) · Vulnerable (0–14 + 60+):{" "}
                    {hv.vulnerable_percentage ?? "—"}%
                  </span>
                </div>
              </div>
              <p className="mt-3 text-[11px] text-secondary-text">
                {hv.source} ({hv.data_year ?? 2025} modelled estimate) · Retrieved:{" "}
                {hv.retrieved_at ? formatDate(hv.retrieved_at) : "Unavailable"}
              </p>
            </>
          ) : (
            <p className="mt-3 text-xs text-secondary-text">
              NO DATA — demographic estimates unavailable for this district.
            </p>
          )}
          <p className="mt-3 rounded-lg border border-border-subtle bg-card-bg p-2.5 text-[11px] text-muted-text">
            {hv.separation_note}
          </p>
        </div>
      </div>

      <div className="mt-5 grid gap-5 md:grid-cols-2">
        <div className="min-w-0 rounded-xl border border-border-subtle bg-card-bg p-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-primary-text">
            Recommendations
          </h4>
          <ul className="mt-2.5 space-y-2 text-xs">
            {assessment.recommendations.map((rec, idx) => (
              <li key={idx} className="rounded-lg border border-border-subtle bg-muted-bg p-3">
                <div className="flex items-center justify-between gap-2">
                  <strong className="text-primary-text">{rec.title}</strong>
                  <Badge variant={rec.priority === "high" ? "red" : rec.priority === "medium" ? "orange" : "neutral"}>
                    {rec.priority}
                  </Badge>
                </div>
                <p className="mt-1 text-secondary-text">{rec.recommendation_text}</p>
              </li>
            ))}
          </ul>
        </div>

        <div className="min-w-0 rounded-xl border border-border-subtle bg-card-bg p-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-primary-text">
            Methodology &amp; Data-Class Notices
          </h4>
          <ul className="mt-2.5 space-y-1.5 text-xs text-secondary-text">
            {assessment.warnings.map((w, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <span>•</span>
                <span>{w}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </Card>
  );
}

export function DistrictAssessmentWorkspace() {
  const { state: auth } = useAuth();
  const [meta, setMeta] = useState<DistrictAssessmentMetaResponse | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);
  const [selectedState, setSelectedState] = useState("Uttar Pradesh");
  const [districtId, setDistrictId] = useState("");
  const [mode, setMode] = useState<"forecast" | "historical" | "observational">("forecast");
  const [horizon, setHorizon] = useState<24 | 48 | 72>(24);
  const [observationDate, setObservationDate] = useState(defaultHistoricalDate);
  const [preview, setPreview] = useState<DistrictAssessmentPreviewResponse | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [result, setResult] = useState<DistrictAssessmentRecord | null>(null);
  const [history, setHistory] = useState<DistrictAssessmentRecord[]>([]);

  async function refreshHistory() {
    try {
      const page = await getDistrictAssessments(1, 10);
      setHistory(page.results);
    } catch {
      // Non-fatal history refresh failure
    }
  }

  useEffect(() => {
    let active = true;
    getDistrictAssessmentMeta(selectedState)
      .then((res) => {
        if (!active) return;
        setMeta(res);
        setMetaError(null);
        const preferred =
          res.districts.find((d) => d.district_name === "Meerut") ?? res.districts[0];
        if (preferred) setDistrictId(preferred.district_id);
      })
      .catch((err: unknown) => {
        if (!active) return;
        setMetaError(err instanceof Error ? err.message : "Failed to load UP districts.");
      });
    void refreshHistory();
    return () => {
      active = false;
    };
  }, [selectedState]);

  useEffect(() => {
    if (!districtId) return;
    let active = true;
    setPreviewLoading(true);
    getDistrictAssessmentPreview(districtId, horizon)
      .then((res) => {
        if (!active) return;
        setPreview(res);
      })
      .catch(() => {
        if (!active) return;
        setPreview(null);
      })
      .finally(() => {
        if (active) setPreviewLoading(false);
      });
    return () => {
      active = false;
    };
  }, [districtId, horizon]);

  async function handleGenerate(event: React.FormEvent) {
    event.preventDefault();
    if (auth.status !== "ready" || !auth.user || !districtId) return;
    setSubmitting(true);
    setSubmitError(null);
    try {
      const { csrfToken } = await getCsrfToken();
      const created = await createDistrictAssessment(
        {
          state_name: selectedState,
          district_id: districtId,
          assessment_mode: mode,
          horizon_hours: mode === "forecast" ? horizon : 24,
          ...(mode === "historical" && observationDate ? { observation_date: observationDate } : {}),
        },
        csrfToken,
      );
      setResult(created);
      await refreshHistory();
    } catch (err: unknown) {
      setSubmitError(
        err instanceof ApiError || err instanceof Error
          ? err.message
          : "District assessment request failed.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function loadSavedRun(id: number) {
    setSubmitError(null);
    setSubmitting(true);
    try {
      const detail = await getDistrictAssessmentDetail(id);
      setResult(detail);
    } catch (err: unknown) {
      setSubmitError(err instanceof Error ? err.message : "Failed to load saved assessment.");
    } finally {
      setSubmitting(false);
    }
  }

  if (metaError) {
    return <ErrorPanel error={metaError} retry={() => setSelectedState("Uttar Pradesh")} />;
  }
  if (!meta) {
    return <LoadingPanel label="Loading all 75 Uttar Pradesh districts…" />;
  }

  const fp = preview?.forecast_preview;
  const dm = preview?.demographics;
  const readiness = preview?.readiness;

  return (
    <div className="space-y-6">
      <div className="assessment-workspace-grid grid min-w-0 gap-6 lg:grid-cols-[minmax(20rem,0.85fr)_minmax(0,1.15fr)] xl:grid-cols-[minmax(22rem,0.82fr)_minmax(0,1.18fr)]">
        <Card className="assessment-form-panel min-w-0 p-5 sm:p-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border-subtle pb-4">
            <h2 className="font-semibold text-primary-text">1. Select state &amp; district</h2>
            <Badge variant="cyan">{meta.districts.length} districts</Badge>
          </div>
          <form onSubmit={handleGenerate} className="mt-4 space-y-4">
            <label className="block min-w-0 text-sm text-secondary-text">
              State
              <select
                value={selectedState}
                onChange={(e) => setSelectedState(e.target.value)}
                aria-label="State"
                className="mt-1.5 min-h-11 w-full min-w-0 max-w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text"
              >
                {meta.states.map((st) => (
                  <option key={st.name} value={st.name}>
                    {st.name} ({st.district_count} districts)
                  </option>
                ))}
              </select>
            </label>

            <label className="block min-w-0 text-sm text-secondary-text">
              District (All 75 Uttar Pradesh ADM2 Districts)
              <select
                value={districtId}
                onChange={(e) => {
                  setDistrictId(e.target.value);
                  setResult(null);
                }}
                aria-label="District"
                className="mt-1.5 min-h-11 w-full min-w-0 max-w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text"
              >
                {meta.districts.map((d) => (
                  <option key={d.district_id} value={d.district_id}>
                    {d.district_name} — Forecast: {d.forecast_available ? "READY" : "MISSING"} · WorldPop:{" "}
                    {d.demographic_status}
                  </option>
                ))}
              </select>
            </label>

            <div className="space-y-1.5 rounded-xl border border-border-subtle bg-muted-bg p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-primary-text">Data readiness</span>
                <Badge
                  variant={
                    mode === "forecast"
                      ? readiness?.forecast_ready
                        ? "green"
                        : "orange"
                      : mode === "historical"
                        ? readiness?.historical_ready
                          ? "green"
                          : "orange"
                        : readiness?.observational_ready
                          ? "green"
                          : "orange"
                  }
                >
                  {mode === "forecast"
                    ? readiness?.forecast_ready
                      ? `FORECAST READY (${horizon}h)`
                      : "FORECAST UNAVAILABLE"
                    : mode === "historical"
                      ? readiness?.historical_ready
                        ? "HISTORICAL ARCHIVE READY"
                        : "HISTORICAL UNAVAILABLE"
                      : readiness?.observational_ready
                        ? "OBSERVATIONAL READY"
                        : "INSUFFICIENT OBSERVATIONS"}
                </Badge>
              </div>
              {preview && (
                <p className="break-words font-mono text-[11px] text-muted-text">
                  ID: {preview.district_id} · Interior centroid: {preview.centroid_lat ?? "—"},{" "}
                  {preview.centroid_lon ?? "—"}
                </p>
              )}
              {mode === "observational" && readiness?.observational_reason && (
                <p className="text-warning-text">{readiness.observational_reason}</p>
              )}
            </div>

            <div className="min-w-0 space-y-2">
              <span className="block text-sm text-secondary-text">Assessment mode</span>
              <select
                value={mode}
                onChange={(e) => {
                  const val = e.target.value;
                  setMode(
                    val === "historical"
                      ? "historical"
                      : val === "observational"
                        ? "observational"
                        : "forecast",
                  );
                  setResult(null);
                }}
                aria-label="Assessment mode"
                className="min-h-11 w-full min-w-0 max-w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text"
              >
                <option value="forecast">A. Current / Forecast Assessment (Open-Meteo spatial grid)</option>
                <option value="historical">B. Historical Weather Assessment (Open-Meteo Reanalysis Archive)</option>
                <option value="observational">C. Ground Observational Assessment (Station records only)</option>
              </select>
            </div>

            {mode === "forecast" && (
              <div>
                <span className="mb-1.5 block text-sm text-secondary-text">Forecast horizon</span>
                <div className="flex flex-wrap gap-2" role="group" aria-label="Forecast horizon selector">
                  {([24, 48, 72] as const).map((h) => (
                    <button
                      key={h}
                      type="button"
                      onClick={() => setHorizon(h)}
                      aria-pressed={horizon === h}
                      className={`min-h-9 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors ${
                        horizon === h
                          ? "bg-primary text-on-primary"
                          : "border border-border-subtle bg-card-bg text-secondary-text hover:text-primary-text"
                      }`}
                    >
                      {h}h forecast
                    </button>
                  ))}
                </div>
              </div>
            )}

            {mode === "historical" && (
              <label className="block min-w-0 text-sm text-secondary-text">
                Historical reanalysis date
                <input
                  type="date"
                  value={observationDate}
                  max={defaultHistoricalDate()}
                  onChange={(e) => setObservationDate(e.target.value)}
                  className="mt-1.5 min-h-11 w-full min-w-0 max-w-full rounded-xl border border-border-subtle bg-card-bg px-3 text-primary-text"
                />
                <span className="mt-1.5 block text-[11px] leading-4 text-muted-text">
                  Retrieves hourly Open-Meteo Archive reanalysis data for the selected district centroid; clearly labelled as modelled historical data.
                </span>
              </label>
            )}

            <div className="space-y-3 rounded-xl border border-border-subtle bg-muted-bg p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-primary-text">
                  Real Weather Preview ({horizon}h)
                </strong>
                {fp && (
                  <Badge variant={zoneBadgeVariant(fp.risk_zone)}>
                    {fp.risk_zone} — {fp.risk_category}
                  </Badge>
                )}
              </div>
              {previewLoading ? (
                <p className="text-secondary-text">Loading district weather &amp; demographics…</p>
              ) : fp ? (
                <>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div className="rounded-lg bg-card-bg p-3">
                      <span className="block text-[11px] text-muted-text">Temp / Apparent</span>
                      <span className="font-semibold text-primary-text">
                        {fp.temperature_c ?? "—"} °C · {fp.apparent_temperature_c ?? "—"} °C
                      </span>
                    </div>
                    <div className="rounded-lg bg-card-bg p-3">
                      <span className="block text-[11px] text-muted-text">Humidity / Wind</span>
                      <span className="font-semibold text-primary-text">
                        {fp.relative_humidity_percent ?? "—"}% · {fp.wind_speed_kmh ?? "—"} km/h
                      </span>
                    </div>
                  </div>
                  <p className="break-words text-[11px] leading-4 text-secondary-text">
                    Heat Index: <strong>{fp.heat_index_c ?? "—"} °C</strong> · Samples:{" "}
                    {fp.valid_sample_count}/{fp.sample_point_count} · {fp.weather_source}
                    <br />
                    Timestamp: {fp.weather_timestamp ? formatDate(fp.weather_timestamp) : "Unavailable"} · Retrieved:{" "}
                    {fp.weather_retrieved_at ? formatDate(fp.weather_retrieved_at) : "Unavailable"}
                  </p>
                </>
              ) : (
                <p className="text-secondary-text">District forecast preview unavailable.</p>
              )}

              <div className="border-t border-border-subtle pt-3">
                <strong className="block text-primary-text">Population &amp; Age Vulnerability</strong>
                {dm && dm.status === "AVAILABLE" ? (
                  <p className="mt-1 text-[11px] leading-4 text-secondary-text">
                    Total: <strong>{formatCompactPop(dm.total_population)}</strong> · Density:{" "}
                    <strong>
                      {dm.population_density != null
                        ? `${Math.round(dm.population_density).toLocaleString()} /km²`
                        : "NO DATA"}
                    </strong>
                    <br />
                    Children (0–14): {formatCompactPop(dm.children_population)} ({dm.children_percentage}%) · Working:{" "}
                    {formatCompactPop(dm.working_age_population)} ({dm.working_age_percentage}%) · Elderly (60+):{" "}
                    {formatCompactPop(dm.elderly_population)} ({dm.elderly_percentage}%)
                    <br />
                    {dm.source} ({dm.data_year}) · Retrieved:{" "}
                    {dm.retrieved_at ? formatDate(dm.retrieved_at) : "Unavailable"}
                  </p>
                ) : (
                  <p className="mt-1 text-[11px] text-secondary-text">WorldPop demographics unavailable.</p>
                )}
              </div>
            </div>

            {submitError && <p role="alert" className="text-sm text-danger-text">{submitError}</p>}
            <div className="assessment-submit-action">
              <Button type="submit" disabled={submitting || !districtId} className="w-full">
                {submitting ? "Generating assessment…" : "Generate Assessment"}
              </Button>
            </div>
          </form>
        </Card>

        <div className="assessment-result-panel min-w-0">
          {submitting ? (
            <LoadingPanel label="Calculating and persisting district assessment…" />
          ) : result ? (
            <DistrictAssessmentResultCard assessment={result} />
          ) : (
            <Card className="p-5 sm:p-6">
              <EmptyState
                title="District assessment result will appear here"
                detail="Select any of Uttar Pradesh's 75 districts and click Generate Assessment to persist and inspect the full environmental heat-hazard and WorldPop vulnerability report."
              />
            </Card>
          )}
        </div>
      </div>

      <Card className="min-w-0 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h3 className="font-semibold text-primary-text">Saved Statewide District Assessments</h3>
            <p className="mt-0.5 text-xs text-secondary-text">
              Persisted district assessments across all 75 Uttar Pradesh districts; click View to load the full saved breakdown.
            </p>
          </div>
          <Badge variant="cyan">{history.length} recent</Badge>
        </div>
        {history.length === 0 ? (
          <p className="mt-3 text-xs text-secondary-text">No district assessments saved yet. Generate one above.</p>
        ) : (
          <div
            role="region"
            aria-label="Scrollable district assessment table"
            tabIndex={0}
            className="mt-4 overflow-x-auto"
          >
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border-subtle text-muted-text">
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">District</th>
                  <th className="py-2 pr-3">Mode</th>
                  <th className="py-2 pr-3">Hazard</th>
                  <th className="py-2 pr-3">Temp / HI</th>
                  <th className="py-2 pr-3">Data Class</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Action</th>
                </tr>
              </thead>
              <tbody>
                {history.map((item) => (
                  <tr key={item.id} className="border-b border-border-subtle/70">
                    <td className="py-2 pr-3 font-mono">#{item.id}</td>
                    <td className="py-2 pr-3 font-semibold text-primary-text">{item.district_name}</td>
                    <td className="py-2 pr-3">
                      {item.assessment_mode}
                      {item.horizon_hours ? ` (${item.horizon_hours}h)` : ""}
                      {item.observation_date ? ` (${item.observation_date})` : ""}
                    </td>
                    <td className="py-2 pr-3">
                      <Badge variant={zoneBadgeVariant(item.environmental_heat_hazard.risk_zone)}>
                        {item.environmental_heat_hazard.risk_zone} — {item.environmental_heat_hazard.risk_category}
                      </Badge>
                    </td>
                    <td className="py-2 pr-3">
                      {item.environmental_heat_hazard.temperature_c ?? "—"} °C /{" "}
                      {item.environmental_heat_hazard.heat_index_c ?? "—"} °C
                    </td>
                    <td className="py-2 pr-3">{item.data_class}</td>
                    <td className="py-2 pr-3">{item.status}</td>
                    <td className="py-2">
                      <button
                        type="button"
                        onClick={() => void loadSavedRun(item.id)}
                        className="rounded-lg border border-primary/30 bg-light-blue px-2.5 py-1 font-semibold text-primary hover:bg-primary hover:text-on-primary"
                      >
                        View
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
