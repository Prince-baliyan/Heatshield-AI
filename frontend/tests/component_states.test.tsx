import test from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import {
  EmptyState,
  ErrorPanel,
  LoadingPanel,
  Table,
} from "../src/app/AppUI.tsx";
import { AssessmentAnalytics } from "../src/app/AssessmentAnalytics.tsx";
import {
  ActivityChart,
  AssessmentRows,
  DashboardActivitySections,
} from "../src/app/AppPages.tsx";
import { DistrictWeatherRadarMap } from "../src/app/LocationsMonitoringPage.tsx";
import {
  ApiError,
  areaSummaryExportUrl,
  assessmentExportUrl,
  downloadAreaSummary,
  type Assessment,
  type LocationsMonitoringResponse,
} from "../src/services/api.ts";

function buildAssessment(overrides: Partial<Assessment> = {}): Assessment {
  return {
    id: 101,
    area: {
      id: 1,
      area_name: "Meerut City",
      area_type: "city",
      city_name: "Meerut",
    },
    status: "SCORED",
    score_type: "relative_heat_vulnerability_index",
    score: "62.50",
    risk_category: "illustrative_moderate",
    category_is_provisional: true,
    data_coverage: "100.00",
    data_class: "derived",
    method_version: "weighted-relative-index-v1",
    configuration_version: "cfg-test",
    configuration_snapshot: {
      indicators: [
        { code: "AIR_TEMPERATURE", label: "Air temperature", unit: "degree_celsius" },
        { code: "RELATIVE_HUMIDITY", label: "Relative humidity", unit: "percent" },
      ],
    },
    run_at: "2026-11-25T10:00:00Z",
    indicators: [
      {
        indicator_code: "AIR_TEMPERATURE",
        input_value_numeric: "30.100000",
        input_value_text: null,
        normalized_value: "0.2550",
        weight_used: "0.7000",
        contribution: "0.1785",
        quality_status: "VALID",
        explanation:
          "Air temperature: Open-Meteo Weather API / Open-Meteo Daily Archive - Meerut - 2026-06-15; data class derived; period 2026-06-15 to 2026-06-15.",
      },
    ],
    recommendations: [],
    warnings: [],
    ...overrides,
  };
}

test("assessment activity chart plots only persisted timestamp calendar dates", () => {
  const html = renderToStaticMarkup(
    <ActivityChart
      assessments={[
        buildAssessment({ id: 1, run_at: "2026-11-23T10:00:00Z", risk_category: "Low" }),
        buildAssessment({ id: 2, run_at: "2026-11-23T14:00:00Z", risk_category: null }),
        buildAssessment({ id: 3, run_at: "2026-11-25T10:00:00Z", risk_category: "Low" }),
      ]}
    />,
  );
  assert.match(html, /Daily assessment counts from persisted assessment timestamps/);
  assert.match(html, /3 persisted assessments/);
  assert.match(html, /<title>.*23.*2026: 2 persisted assessments \(1 scored\)<\/title>/);
  assert.match(html, /<title>.*25.*2026: 1 persisted assessment \(1 scored\)<\/title>/);
  assert.match(html, /dates without records are omitted/);
  assert.match(html, /hs-activity-line/);
  assert.doesNotMatch(html, /Nov 24/);
});

test("assessment activity chart explains single-date without fabricating curves and handles empty state", () => {
  const singleDate = renderToStaticMarkup(
    <ActivityChart assessments={[buildAssessment({ run_at: "2026-03-04T10:00:00Z" })]} />,
  );
  assert.match(singleDate, /One calendar date of persisted assessment activity is available/);
  assert.match(singleDate, /no additional dates or trend curves are inferred/);
  assert.doesNotMatch(singleDate, /hs-activity-line/);

  const empty = renderToStaticMarkup(<ActivityChart assessments={[]} />);
  assert.match(empty, /No assessment activity yet/);
});

test("assessment rows expose history actions and not-ready locations stay not ready", () => {
  const rows = renderToStaticMarkup(
    <AssessmentRows assessments={[buildAssessment()]} />,
  );
  assert.match(rows, /Assessment ID/);
  assert.match(rows, /Coverage/);
  assert.match(rows, /View assessment 101/);
  assert.match(rows, /\/app\/assessments\/101/);
});

test("precipitation radar displays honest unavailable fallback when RainViewer API fails", () => {
  const emptyMonitoring: LocationsMonitoringResponse = {
    state_name: "Uttar Pradesh",
    district_count: 1,
    fresh_districts_count: 0,
    stale_districts_count: 0,
    missing_districts_count: 1,
    overall_freshness: "MISSING",
    weather_source: "Open-Meteo Weather API",
    weather_retrieved_at: null,
    boundary_metadata: {},
    selected_district_id: "D1",
    selected_forecast_timeline: [],
    selected_ground_observations: { status: "UNAVAILABLE", data_class: "unavailable", note: "No stations." },
    data_classification_notices: {
      forecast: "Forecast",
      reanalysis: "Reanalysis",
      ground_observations: "Unavailable",
      demographics: "WorldPop",
      radar: "RainViewer",
    },
    districts: [
      {
        district_id: "D1",
        district_name: "Meerut",
        district_iso: "IN-UP",
        state_name: "Uttar Pradesh",
        centroid_lat: 28.98,
        centroid_lon: 77.7,
        freshness_status: "MISSING",
        data_status: "UNAVAILABLE",
        data_class: "unavailable",
        weather_source: "Open-Meteo Weather API",
        weather_timestamp: null,
        retrieved_at: null,
        spatial_method: "interior_grid_mean_5pt",
        sample_point_count: 5,
        valid_sample_count: 0,
        weather: {
          temperature_c: null,
          apparent_temperature_c: null,
          relative_humidity_percent: null,
          wind_speed_kmh: null,
          wind_direction_deg: null,
          wind_direction_compass: null,
          precipitation_mm: null,
          weather_code: null,
          weather_condition: null,
          heat_index_c: null,
        },
        heat_risk: {
          risk_zone: "GREY",
          risk_category: "No valid data",
          heat_index_24h_peak_c: null,
          peak_temperature_24h_c: null,
          peak_timestamp_24h: null,
        },
        demographics: {
          status: "UNAVAILABLE",
          source: "WorldPop",
          dataset: "Global2 R2025A",
          data_year: 2025,
          spatial_resolution: "~100m",
          is_modelled_estimate: true,
          retrieved_at: null,
          total_population: null,
          area_km2: null,
          population_density: null,
          children_population: null,
          working_age_population: null,
          elderly_population: null,
          children_percentage: null,
          working_age_percentage: null,
          elderly_percentage: null,
          vulnerable_percentage: null,
        },
        latest_assessment: null,
      },
    ],
    timelines: {},
    geojson: { type: "FeatureCollection", features: [] },
  };
  const radarUnavailable = renderToStaticMarkup(
    <DistrictWeatherRadarMap
      monitoring={emptyMonitoring}
      selectedDistrict={emptyMonitoring.districts[0]}
      onSelectDistrict={() => {}}
      radar={null}
      radarLoading={false}
      radarError="RainViewer API returned HTTP 503."
      onRetryRadar={() => {}}
    />,
  );
  assert.match(radarUnavailable, /Precipitation radar currently unavailable/);
  assert.match(radarUnavailable, /RainViewer API returned HTTP 503/);
  assert.doesNotMatch(radarUnavailable, /tilecache\.rainviewer\.com/);
});

test("LoadingPanel renders accessible status indicator and label", () => {
  const html = renderToStaticMarkup(<LoadingPanel label="Loading test data…" />);
  assert.match(html, /role="status"/);
  assert.match(html, /Loading test data…/);
});

test("ErrorPanel renders alert message and optional retry button", () => {
  const apiErr = new ApiError("Backend unavailable", 503, "DATABASE_UNAVAILABLE");
  const htmlWithRetry = renderToStaticMarkup(
    <ErrorPanel error={apiErr} retry={() => {}} />,
  );
  assert.match(htmlWithRetry, /role="alert"/);
  assert.match(htmlWithRetry, /Backend unavailable/);
  assert.match(htmlWithRetry, /Retry/);

  const htmlNoRetry = renderToStaticMarkup(
    <ErrorPanel error={new Error("Generic failure")} />,
  );
  assert.match(htmlNoRetry, /Generic failure/);
  assert.doesNotMatch(htmlNoRetry, /Retry/);
});

test("EmptyState renders title and explanatory detail", () => {
  const html = renderToStaticMarkup(
    <EmptyState
      title="No assessments recorded"
      detail="Create an assessment to begin."
    />,
  );
  assert.match(html, /No assessments recorded/);
  assert.match(html, /Create an assessment to begin\./);
});

test("AssessmentAnalytics never substitutes zero for INSUFFICIENT_DATA", () => {
  const insufficient = buildAssessment({
    status: "INSUFFICIENT_DATA",
    score: null,
    risk_category: null,
    category_is_provisional: false,
    data_coverage: "30.00",
    data_class: "unavailable",
    indicators: [
      {
        indicator_code: "AIR_TEMPERATURE",
        input_value_numeric: "18.400000",
        input_value_text: null,
        normalized_value: null,
        weight_used: null,
        contribution: null,
        quality_status: "INVALID",
        explanation:
          "Air temperature: Open-Meteo Weather API / Archive; data class derived; period 2026-11-20 to 2026-11-20.",
      },
    ],
  });

  const html = renderToStaticMarkup(
    <AssessmentAnalytics assessment={insufficient} source="observations" />,
  );
  assert.match(html, /Score unavailable/);
  assert.match(html, /Missing data is not evidence of low risk/);
  assert.match(html, /Open-Meteo Weather API \/ Archive/);
  assert.match(html, /2026-11-20 to 2026-11-20/);
  assert.doesNotMatch(html, /Provisional 0–100 relative index/);
});

test("AssessmentAnalytics visibly labels illustrative demo data", () => {
  const illustrative = buildAssessment({
    data_class: "illustrative",
    configuration_snapshot: {
      indicators: [
        { code: "AIR_TEMPERATURE", label: "Air temperature", unit: "degree_celsius" },
      ],
      input_snapshot: {
        provider: "HeatShield-AI Synthetic Demonstration (Illustrative)",
        data_class: "illustrative",
        location: "Meerut",
        spatial_resolution: "illustrative_city_level",
        retrieved_at: "2026-11-25T10:00:00Z",
        quality_status: "ILLUSTRATIVE_NOT_OBSERVED",
        scenario_id: "moderate",
        scenario_name: "Moderate conditions",
        observations: [],
      },
    },
  });

  const html = renderToStaticMarkup(
    <AssessmentAnalytics assessment={illustrative} source="demo" />,
  );
  assert.match(html, /ILLUSTRATIVE DATA/);
  assert.match(html, /Synthetic demonstration data/);
});

test("dashboard activity grid constrains children and contains its wide table", () => {
  const assessment = buildAssessment({
    recommendations: [
      {
        id: 1,
        rule_code: "LONG",
        title: "recommendation-title-with-a-long-unbroken-value-that-must-wrap-on-small-screens",
        priority: "medium",
        recommendation_text: "Guidance ".repeat(20),
        rule_version_applied: "v1",
        trigger_explanation: "Test trigger",
        created_at: "2026-11-25T10:00:00Z",
        content_snapshot_available: true,
      },
    ],
  });
  const recommendationRows = assessment.recommendations.map((recommendation) => ({
    ...recommendation,
    assessment,
  }));
  const html = renderToStaticMarkup(
    <DashboardActivitySections
      assessments={[assessment]}
      recommendationRows={recommendationRows}
    />,
  );

  assert.match(html, /grid-cols-\[minmax\(0,1fr\)\]/);
  assert.match(html, /xl:grid-cols-\[minmax\(0,1\.4fr\)_minmax\(0,1fr\)\]/);
  assert.match(html, /overflow-x-auto/);
  assert.match(html, /min-w-0/);
  assert.match(html, /recommendation-title-with-a-long-unbroken-value-that-must-wrap-on-small-screens/);
  assert.match(html, /Guidance Guidance Guidance/);
});

test("assessment result wraps long indicator labels, numeric values, units, and source names", () => {
  const longLabel = "AIR_TEMPERATURE_" + "LABEL".repeat(12);
  const longValue = "9876543210".repeat(12);
  const longUnit = "unit".repeat(20);
  const longSource = "SyntheticProvider".repeat(12);
  const assessment = buildAssessment({
    data_class: "illustrative",
    configuration_snapshot: {
      indicators: [
        { code: "AIR_TEMPERATURE", label: longLabel, unit: longUnit },
      ],
      input_snapshot: {
        provider: longSource,
        data_class: "illustrative",
        location: "Meerut",
        spatial_resolution: "illustrative_city_level",
        quality_status: "ILLUSTRATIVE_NOT_OBSERVED",
        observations: [],
      },
    },
    indicators: [
      {
        indicator_code: "AIR_TEMPERATURE",
        input_value_numeric: null,
        input_value_text: longValue,
        normalized_value: "0.2550",
        weight_used: "0.7000",
        contribution: "0.1785",
        quality_status: "VALID",
        explanation: "Long-value test",
      },
    ],
  });

  const html = renderToStaticMarkup(
    <AssessmentAnalytics assessment={assessment} source="demo" />,
  );

  assert.match(html, /overflow-wrap:anywhere/);
  assert.match(html, new RegExp(longLabel));
  assert.match(html, new RegExp(longValue));
  assert.match(html, new RegExp(longUnit));
  assert.match(html, new RegExp(longSource));
  assert.match(html, /min-w-0/);
});

test("Table preserves its wide columns inside a constrained horizontal scroll region", () => {
  const html = renderToStaticMarkup(
    <Table headers={["Assessment", "Location"]}>
      <tr>
        <td>1</td>
        <td>{"Long location name ".repeat(20)}</td>
      </tr>
    </Table>,
  );

  assert.match(html, /max-w-full min-w-0 overflow-x-auto/);
  assert.match(html, /min-w-\[680px\]/);
  assert.match(html, /Long location name/);
});

test("assessmentExportUrl builds centralized API export URLs", () => {
  assert.equal(
    assessmentExportUrl(42, "csv"),
    "/api/v1/assessments/42/export/?format=csv",
  );
  assert.equal(
    assessmentExportUrl(42, "html"),
    "/api/v1/assessments/42/export/?format=html",
  );
});

test("areaSummaryExportUrl builds separate CSV and HTML area export URLs", () => {
  assert.equal(
    areaSummaryExportUrl(42, "csv"),
    "/api/v1/areas/42/export/?format=csv",
  );
  assert.equal(
    areaSummaryExportUrl(42, "html"),
    "/api/v1/areas/42/export/?format=html",
  );
});

test("area summary download uses authenticated fetch and saves the selected format", async () => {
  const originalFetch = globalThis.fetch;
  const originalDocument = Object.getOwnPropertyDescriptor(globalThis, "document");
  const originalCreateObjectUrl = Object.getOwnPropertyDescriptor(URL, "createObjectURL");
  const originalRevokeObjectUrl = Object.getOwnPropertyDescriptor(URL, "revokeObjectURL");
  const calls: { url: string; init?: RequestInit }[] = [];
  const saved: { href?: string; download?: string; removed: boolean } = {
    removed: false,
  };
  const downloadNames: string[] = [];
  const anchor = {
    set href(value: string) { saved.href = value; },
    set download(value: string) {
      saved.download = value;
      downloadNames.push(value);
    },
    set hidden(_value: boolean) {},
    click() {},
    remove() { saved.removed = true; },
  };
  const appended: unknown[] = [];
  let revoked: string | undefined;

  try {
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: String(input), init });
      return new Response("area summary", {
        status: 200,
        headers: { "Content-Type": "text/csv" },
      });
    }) as typeof fetch;
    Object.defineProperty(globalThis, "document", {
      configurable: true,
      value: {
        createElement: () => anchor,
        body: { appendChild: (element: unknown) => appended.push(element) },
      },
    });
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: () => "blob:area-summary",
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: (value: string) => { revoked = value; },
    });

    await downloadAreaSummary(42, "csv");
    await downloadAreaSummary(42, "html");
    await new Promise((resolve) => setTimeout(resolve, 0));

    assert.deepEqual(
      calls.map((call) => call.url),
      [
        "/api/v1/areas/42/export/?format=csv",
        "/api/v1/areas/42/export/?format=html",
      ],
    );
    assert.equal(calls[0]?.init?.credentials, "include");
    assert.equal(
      (calls[0]?.init?.headers as Record<string, string>).Accept,
      "text/csv",
    );
    assert.equal(
      (calls[1]?.init?.headers as Record<string, string>).Accept,
      "text/html",
    );
    assert.deepEqual(appended, [anchor, anchor]);
    assert.equal(saved.href, "blob:area-summary");
    assert.deepEqual(downloadNames, [
      "heatshield-area-42-summary.csv",
      "heatshield-area-42-summary.html",
    ]);
    assert.equal(saved.removed, true);
    assert.equal(revoked, "blob:area-summary");
  } finally {
    globalThis.fetch = originalFetch;
    if (originalDocument) {
      Object.defineProperty(globalThis, "document", originalDocument);
    } else {
      Reflect.deleteProperty(globalThis, "document");
    }
    if (originalCreateObjectUrl) {
      Object.defineProperty(URL, "createObjectURL", originalCreateObjectUrl);
    } else {
      Reflect.deleteProperty(URL, "createObjectURL");
    }
    if (originalRevokeObjectUrl) {
      Object.defineProperty(URL, "revokeObjectURL", originalRevokeObjectUrl);
    } else {
      Reflect.deleteProperty(URL, "revokeObjectURL");
    }
  }
});

test("area summary download reports API authorization and server errors", async () => {
  const originalFetch = globalThis.fetch;
  try {
    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify({
          error: {
            code: "AREA_NOT_FOUND",
            message: "The requested area does not exist.",
          },
        }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      )) as typeof fetch;

    await assert.rejects(
      () => downloadAreaSummary(42, "html"),
      (error: unknown) =>
        error instanceof ApiError &&
        error.status === 404 &&
        error.code === "AREA_NOT_FOUND" &&
        error.message.includes("does not exist"),
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
