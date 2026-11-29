import test from "node:test";
import assert from "node:assert/strict";
import { renderToStaticMarkup } from "react-dom/server";
import { AuthProvider } from "../src/auth/AuthContext.tsx";
import { formatAreaType } from "../src/app/AppUI.tsx";
import { DistrictWeatherRadarMap, LocationsMonitoringPage } from "../src/app/LocationsMonitoringPage.tsx";
import {
  fromDateTimeLocalValue,
  resolveSubmittedRetrievedAt,
  toDateTimeLocalValue,
} from "../src/app/AdminDataManagement.tsx";
import { AssessmentCreatePage } from "../src/app/AssessmentCreatePage.tsx";
import { DistrictAssessmentResultCard } from "../src/app/DistrictAssessmentWorkspace.tsx";
import {
  ApiError,
  createAssessment,
  getWeather,
  saveAdminDataset,
  type AssessmentRequest,
  type DistrictAssessmentRecord,
  type LocationsMonitoringResponse,
  type RainViewerRadarResponse,
} from "../src/services/api.ts";

function buildSampleMonitoringPayload(): LocationsMonitoringResponse {
  return {
    state_name: "Uttar Pradesh",
    district_count: 1,
    fresh_districts_count: 1,
    stale_districts_count: 0,
    missing_districts_count: 0,
    overall_freshness: "FRESH",
    weather_source: "Open-Meteo Weather API",
    weather_retrieved_at: "2026-11-29T00:32:03Z",
    boundary_metadata: { source_name: "geoBoundaries" },
    selected_district_id: "76128533B61760400952464",
    selected_forecast_timeline: [],
    selected_ground_observations: {
      status: "UNAVAILABLE",
      data_class: "unavailable",
      note: "No verified ground station observations stored.",
    },
    data_classification_notices: {
      forecast: "Forecast",
      reanalysis: "Reanalysis",
      ground_observations: "Unavailable",
      demographics: "WorldPop 2025",
      radar: "RainViewer",
    },
    districts: [
      {
        district_id: "76128533B61760400952464",
        district_name: "Meerut",
        district_iso: "IN-UP",
        state_name: "Uttar Pradesh",
        centroid_lat: 28.98,
        centroid_lon: 77.7,
        freshness_status: "FRESH",
        data_status: "AVAILABLE",
        data_class: "forecast",
        weather_source: "Open-Meteo Weather API",
        weather_timestamp: "2026-11-29T06:00:00+05:30",
        retrieved_at: "2026-11-29T00:32:03Z",
        spatial_method: "interior_grid_mean_5pt",
        sample_point_count: 5,
        valid_sample_count: 5,
        weather: {
          temperature_c: 23.8,
          apparent_temperature_c: 24.1,
          relative_humidity_percent: 52,
          wind_speed_kmh: 4.5,
          wind_direction_deg: 95,
          wind_direction_compass: "E",
          precipitation_mm: 0.0,
          weather_code: 1,
          weather_condition: "Mainly clear",
          heat_index_c: 23.6,
        },
        heat_risk: {
          risk_zone: "GREEN",
          risk_category: "Low",
          heat_index_24h_peak_c: 23.6,
          peak_temperature_24h_c: 23.8,
          peak_timestamp_24h: "2026-11-29T14:00:00+05:30",
        },
        demographics: {
          status: "AVAILABLE",
          source: "WorldPop",
          dataset: "Global2 R2025A",
          data_year: 2025,
          spatial_resolution: "~100m",
          is_modelled_estimate: true,
          retrieved_at: "2026-11-28T17:31:46Z",
          total_population: 4450000,
          area_km2: 2610,
          population_density: 1700,
          children_population: 1280000,
          working_age_population: 2710000,
          elderly_population: 452700,
          children_percentage: 28.8,
          working_age_percentage: 61.02,
          elderly_percentage: 10.18,
          vulnerable_percentage: 38.98,
        },
        latest_assessment: null,
      },
    ],
    timelines: {},
    geojson: {
      type: "FeatureCollection",
      features: [
        {
          type: "Feature",
          properties: { shapeID: "76128533B61760400952464", shapeName: "Meerut", shapeISO: "IN-UP" },
          geometry: {
            type: "Polygon",
            coordinates: [[[77.5, 28.8], [77.9, 28.8], [77.9, 29.2], [77.5, 29.2], [77.5, 28.8]]],
          },
        },
      ],
    },
  };
}

test("formatAreaType handles city, ward, null, and undefined", () => {
  assert.equal(formatAreaType("city"), "city");
  assert.equal(formatAreaType("ward"), "ward");
  assert.equal(formatAreaType(null), "unspecified");
  assert.equal(formatAreaType(undefined), "unspecified");
  assert.equal(formatAreaType("   "), "unspecified");
});

test("DistrictWeatherRadarMap renders UP boundaries, 75-district marker controls, and real RainViewer frame attribution", () => {
  const monitoring = buildSampleMonitoringPayload();
  const radar: RainViewerRadarResponse = {
    status: "available",
    source: "RainViewer Weather Maps API",
    api_url: "https://api.rainviewer.com/public/weather-maps.json",
    is_precipitation_radar: true,
    is_heat_risk_radar: false,
    nowcast_available: false,
    nowcast_note: "Past observed radar frames only; public API nowcast predictions were discontinued.",
    max_zoom: 7,
    color_scheme: 2,
    options: "1_1",
    host: "https://tilecache.rainviewer.com",
    generated_at: "2026-11-29T00:20:00Z",
    retrieved_at: "2026-11-29T00:21:00Z",
    frames: [
      {
        time: 1795911600,
        timestamp: "2026-11-29T00:20:00+00:00",
        path: "/v2/radar/8eba7e31eafb",
        tile_url_template: "https://tilecache.rainviewer.com/v2/radar/8eba7e31eafb/256/{z}/{x}/{y}/2/1_1.png",
      },
    ],
    up_coverage: {
      zoom_checked: 6,
      tiles_checked: 6,
      tiles_ok: 6,
      tiles_with_echoes: 0,
      coverage_status: "CLEAR_OR_LIMITED_COVERAGE",
      note: "Verified 6/6 UP radar tiles at zoom 6.",
      verified_sample_tile_urls: [],
    },
    error: null,
    attribution: { label: "Weather data by RainViewer", url: "https://www.rainviewer.com/" },
  };
  const html = renderToStaticMarkup(
    <DistrictWeatherRadarMap
      monitoring={monitoring}
      selectedDistrict={monitoring.districts[0]}
      onSelectDistrict={() => {}}
      radar={radar}
      radarLoading={false}
      radarError={null}
      onRetryRadar={() => {}}
    />,
  );
  assert.match(html, /Weather data by.*RainViewer/);
  assert.match(html, /https:\/\/www\.rainviewer\.com\//);
  assert.match(html, /Precipitation Radar/);
  assert.match(html, /Heat-Risk Overlay/);
  assert.match(html, /data-district-marker="Meerut"/);
  assert.match(html, /tilecache\.rainviewer\.com\/v2\/radar\/8eba7e31eafb\/256\//);

  const loadingHtml = renderToStaticMarkup(<LocationsMonitoringPage />);
  assert.match(loadingHtml, /Live Heat &amp; Weather Monitoring/);
  assert.doesNotMatch(loadingHtml, /Supported Cities/);
});

test("Create Assessment renders solely the statewide UP 75-district workflow without Configured City / Area", () => {
  const html = renderToStaticMarkup(
    <AuthProvider>
      <AssessmentCreatePage />
    </AuthProvider>,
  );
  assert.match(html, /Create assessment/);
  assert.match(html, /75 Uttar Pradesh districts/);
  assert.doesNotMatch(html, /Configured City \/ Area/i);
});

test("dataset retrieved_at conversion handles UTC, positive, and negative timezone offsets deterministically", () => {
  // UTC instant: 2026-11-24T12:30:00.000Z
  const utcIso = "2026-11-24T12:30:00Z";
  assert.equal(toDateTimeLocalValue(utcIso, 0), "2026-11-24T12:30");
  assert.equal(
    fromDateTimeLocalValue("2026-11-24T12:30", 0),
    "2026-11-24T12:30:00.000Z",
  );

  // Positive offset (+05:30 = +330 minutes)
  const istIso = "2026-11-24T18:00:00+05:30";
  const istLocal = toDateTimeLocalValue(istIso, 330);
  assert.equal(istLocal, "2026-11-24T18:00");
  assert.equal(
    fromDateTimeLocalValue(istLocal, 330),
    "2026-11-24T12:30:00.000Z",
  );

  // Negative offset (-05:00 = -300 minutes)
  const estIso = "2026-11-24T07:30:00-05:00";
  const estLocal = toDateTimeLocalValue(estIso, -300);
  assert.equal(estLocal, "2026-11-24T07:30");
  assert.equal(
    fromDateTimeLocalValue(estLocal, -300),
    "2026-11-24T12:30:00.000Z",
  );

  // Unchanged edit round-trip preserves exact original ISO string including seconds
  const preciseIso = "2026-11-24T18:24:42+05:30";
  const initialInput = toDateTimeLocalValue(preciseIso, 330);
  assert.equal(initialInput, "2026-11-24T18:24");
  assert.equal(
    resolveSubmittedRetrievedAt(initialInput, preciseIso, initialInput, 330),
    preciseIso,
  );
  // Modified value converts to the newly selected UTC instant
  assert.equal(
    resolveSubmittedRetrievedAt("2026-11-24T19:00", preciseIso, initialInput, 330),
    "2026-11-24T13:30:00.000Z",
  );

  // Empty and invalid inputs are handled safely without throwing
  assert.equal(toDateTimeLocalValue(""), "");
  assert.equal(toDateTimeLocalValue("not-a-date"), "");
  assert.equal(fromDateTimeLocalValue(""), null);
  assert.equal(fromDateTimeLocalValue("invalid"), null);
  assert.equal(fromDateTimeLocalValue("2026-02-30T12:00", 0), null);
});

test("DistrictAssessmentResultCard renders separated environmental hazard and WorldPop vulnerability blocks", () => {
  const sampleRecord: DistrictAssessmentRecord = {
    id: 76,
    state_name: "Uttar Pradesh",
    district_id: "76128533B53139030259217",
    district_name: "Lucknow",
    district_iso: "IN-UP",
    assessment_mode: "forecast",
    horizon_hours: 48,
    observation_date: null,
    status: "SCORED",
    method_version: "district-heat-hazard-v1",
    data_class: "forecast",
    data_coverage: "100.00",
    data_quality: "VALID",
    environmental_heat_hazard: {
      temperature_c: 24.3,
      apparent_temperature_c: 24.6,
      relative_humidity_percent: 45.6,
      wind_speed_kmh: 2.9,
      heat_index_c: 23.9,
      risk_score: 23.9,
      risk_zone: "GREEN",
      risk_category: "Low",
      weather_source: "Open-Meteo Weather API",
      weather_timestamp: "2026-11-29T12:00:00Z",
      weather_retrieved_at: "2026-11-28T22:58:52Z",
      spatial_method: "interior_grid_mean_5pt",
      sample_point_count: 5,
      valid_sample_count: 5,
    },
    human_vulnerability: {
      status: "AVAILABLE",
      population_density: 3682,
      total_population: 9350000,
      children_population: 2690000,
      working_age_population: 5710000,
      elderly_population: 951400,
      children_percentage: 28.8,
      working_age_percentage: 61.02,
      elderly_percentage: 10.18,
      vulnerable_percentage: 38.98,
      source: "WorldPop Global2 R2025A",
      data_year: 2025,
      retrieved_at: "2026-11-28T17:31:46Z",
      separation_note: "Exposure informs planning only.",
    },
    recommendations: [
      { priority: "low", title: "Standard monitoring", recommendation_text: "Maintain hydration notices." },
    ],
    warnings: ["Forecast assessment reflects modelled atmospheric conditions."],
    readiness_details: {},
    run_at: "2026-11-28T23:06:00Z",
  };
  const html = renderToStaticMarkup(<DistrictAssessmentResultCard assessment={sampleRecord} />);
  assert.match(html, /Lucknow District/);
  assert.match(html, /A\. Environmental Heat Hazard/);
  assert.match(html, /B &amp; C\. Population &amp; Age Vulnerability/);
  assert.match(html, /24\.3 °C/);
  assert.match(html, /3,682 \/km²/);
});

test("API client sends observation payload, CSRF/idempotency headers, and parses structured errors", async () => {
  const originalFetch = globalThis.fetch;
  const calls: { url: string; init: RequestInit | undefined }[] = [];

  try {
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });

      if (url.endsWith("/assessments/")) {
        return new Response(
          JSON.stringify({
            id: 50,
            area: { id: 1, area_name: "Meerut City", area_type: "city", city_name: "Meerut" },
            status: "SCORED",
            score_type: "relative_heat_vulnerability_index",
            score: "58.00",
            risk_category: "illustrative_moderate",
            category_is_provisional: true,
            data_coverage: "100.00",
            data_class: "illustrative",
            method_version: "weighted-relative-index-v1",
            configuration_version: "cfg-test",
            configuration_snapshot: {},
            run_at: "2026-11-26T12:00:00Z",
            indicators: [],
            recommendations: [],
            warnings: [],
          }),
          { status: 201, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.includes("/weather/")) {
        return new Response(
          JSON.stringify({
            error: {
              code: "WEATHER_PROVIDER_UNAVAILABLE",
              message: "The IMD weather provider is not implemented.",
            },
          }),
          { status: 400, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.endsWith("/auth/csrf/")) {
        return new Response(
          JSON.stringify({ csrfToken: "csrf-abc" }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      if (url.endsWith("/admin/datasets/7/")) {
        return new Response(
          JSON.stringify({ id: 7, retrieved_at: "2026-11-24T12:30:00.000Z" }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        );
      }

      return new Response(
        JSON.stringify({ error: { code: "NOT_FOUND", message: "Missing" } }),
        { status: 404, headers: { "Content-Type": "application/json" } },
      );
    }) as typeof fetch;

    const payload: AssessmentRequest = {
      area_id: 1,
      source: "observations",
      assessment_mode: "historical",
      observation_date: "2026-06-15",
    };
    const created = await createAssessment(payload, "csrf-xyz", "idem-123");
    assert.equal(created.id, 50);
    assert.equal(created.score, "58.00");

    const postCall = calls.find((c) => c.url.endsWith("/assessments/"));
    assert.ok(postCall);
    assert.equal(postCall.init?.method, "POST");
    assert.equal(postCall.init?.credentials, "include");
    assert.deepEqual(JSON.parse(String(postCall.init?.body)), {
      area_id: 1,
      source: "observations",
      assessment_mode: "historical",
      observation_date: "2026-06-15",
    });
    const postHeaders = postCall.init?.headers as Record<string, string>;
    assert.equal(postHeaders["X-CSRFToken"], "csrf-xyz");
    assert.equal(postHeaders["Idempotency-Key"], "idem-123");

    await assert.rejects(
      () => getWeather("Meerut", "standard"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.status === 400 &&
        err.code === "WEATHER_PROVIDER_UNAVAILABLE" &&
        /not implemented/i.test(err.message),
    );

    const saved = await saveAdminDataset(
      {
        source: 1,
        dataset_name: "Test",
        data_class: "derived",
        spatial_resolution: "city",
        published_at: null,
        coverage_start: null,
        coverage_end: null,
        retrieved_at: "2026-11-24T12:30:00.000Z",
        file_hash: null,
        transformation_notes: null,
        is_active: true,
      },
      7,
    );
    assert.equal(saved.retrieved_at, "2026-11-24T12:30:00.000Z");

    globalThis.fetch = (async () => {
      throw new TypeError("Failed to fetch");
    }) as typeof fetch;
    await assert.rejects(
      () => getWeather("Meerut", "standard"),
      (err: unknown) =>
        err instanceof ApiError &&
        err.status === null &&
        err.code === "NETWORK_ERROR",
    );
  } finally {
    globalThis.fetch = originalFetch;
  }
});
