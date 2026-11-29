const API_BASE_URL = (
  import.meta.env.VITE_API_BASE_URL || "/api/v1"
).replace(/\/+$/, "");

export interface HealthResponse {
  service: string;
  status: "ok" | "degraded";
  database: "ok" | "error";
}

export interface CityIdentity {
  id: number;
  name: string;
  state_name: string;
  country_code: string;
  status: string;
}

export interface CityCoverage {
  status: "SUPPORTED";
  ready_area_count: number;
  total_area_count: number;
  required_indicators: string[];
}

export interface City extends CityIdentity {
  coverage: CityCoverage;
}

export interface Area {
  id: number;
  city_id: number;
  city: CityIdentity;
  area_code: string | null;
  area_name: string;
  area_type?: string | null;
  latitude: number | null;
  longitude: number | null;
  assessment_ready?: boolean;
  is_assessment_ready?: boolean;
  readiness_status?: "READY" | "NOT_READY" | string;
  readiness_reasons?: string[];
  available_indicators?: string[];
  missing_indicators?: string[];
  latest_observation_period?: {
    start: string | null;
    end: string | null;
  } | null;
  observation_age_days?: number | null;
  max_observation_age_days?: number;
  freshness_status?: "FRESH" | "STALE" | "MISSING" | string;
  geometry_limitation?: string;
}

export interface PaginatedResponse<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface WeatherObservation {
  indicator_code: string;
  value: number | string | null;
  unit: string | null;
  measurement_period?: string | null;
  valid_at?: string | null;
  quality_status?: string | null;
  source_record_id?: string | null;
}

export interface WeatherDataClassMetric {
  value: number | null;
  unit?: string | null;
  quality_status?: string | null;
}

export interface WeatherDataClasses {
  current_forecast: {
    label: string;
    classification: string;
    is_forecast: boolean;
    assessment_eligible: boolean;
    endpoint: string;
    source: string | null;
    retrieved_at: string | null;
    valid_at: string | null;
    values: Record<string, WeatherDataClassMetric>;
    note: string;
  };
  historical_weather: {
    label: string;
    classification: string;
    is_reanalysis_modelled: boolean;
    is_direct_station_observation: boolean;
    endpoint: string;
    source: string | null;
    dataset_name: string | null;
    data_class: string | null;
    assessment_eligible: boolean;
    retrieved_at: string | null;
    period_start: string | null;
    period_end: string | null;
    values: Record<string, WeatherDataClassMetric>;
    hourly_reanalysis_sample: {
      valid_at: string;
      values: Record<string, number | null>;
      units: Record<string, string>;
    } | null;
    note: string;
  };
  historical_forecast: {
    label: string;
    classification: string;
    assessment_eligible: boolean;
    endpoint: string;
    sample: {
      source: string;
      endpoint: string;
      forecast_initialized_at: string;
      valid_at: string;
      values: Record<string, WeatherDataClassMetric>;
    } | null;
    note: string;
  };
  assessment_eligible_observations: {
    label: string;
    classification: string;
    readiness_status: string;
    assessment_ready: boolean;
    readiness_reasons: string[];
    current_window_max_age_days: number;
    historical_window_max_age_days: number;
    current_window_eligible_dates: string[];
    historical_window_eligible_dates: string[];
    note: string;
  };
}

export interface WeatherResponse {
  source: string;
  data_class: string;
  location: string;
  spatial_resolution: string;
  retrieved_at?: string;
  classification?: "observation" | "forecast" | "mixed" | "illustrative" | string;
  missing_data?: {
    count: number;
    indicators: string[];
  };
  ingestion_run?: {
    id: number;
    status: string;
    completed_at: string | null;
  } | null;
  forecast_horizon_hours?: number[];
  scenario_id?: string;
  scenario_name?: string;
  scoring_eligibility?: string;
  scoring_note?: string | null;
  data_classes?: WeatherDataClasses;
  observations: WeatherObservation[];
  quality_status: string;
}

export interface ForecastRiskHorizon {
  horizon_hours: number;
  risk_zone: "GREEN" | "YELLOW" | "RED" | "UNAVAILABLE";
  risk_label: string;
  temperature: number | null;
  relative_humidity: number | null;
  data_completeness_percent: number;
  data_quality_status: "VALID" | "PARTIAL" | "MISSING" | "UNAVAILABLE";
  prediction_confidence: {
    level: "HIGH" | "MEDIUM" | "LOW" | null;
    percent: number | null;
    statement: string;
  };
  missing_indicators: string[];
  risk_factors: string[];
  recommendations: string[];
}

export interface ForecastRiskResponse {
  area: { id: number; name: string; city: string };
  classification: string;
  method: string;
  not_ai_accuracy: boolean;
  not_ml_model: boolean;
  source: string | null;
  source_url: string | null;
  retrieved_at: string | null;
  horizons: ForecastRiskHorizon[];
  missing_data: boolean;
  missing_data_reason?: string | null;
  district_boundaries_available: boolean;
  district_coverage_note: string;
}

export interface DistrictDemographics {
  status: "AVAILABLE" | "FAILED" | "PENDING" | "UNAVAILABLE";
  source: string;
  dataset: string;
  data_year: number;
  spatial_resolution: string;
  is_modelled_estimate: boolean;
  retrieved_at: string | null;
  total_population: number | null;
  area_km2: number | null;
  population_density: number | null;
  children_population: number | null;
  working_age_population: number | null;
  elderly_population: number | null;
  children_percentage: number | null;
  working_age_percentage: number | null;
  elderly_percentage: number | null;
  vulnerable_percentage: number | null;
  agesex_coverage: number | null;
  age_sum_difference: number | null;
  bands?: Record<string, unknown>;
  error_message?: string | null;
}

export interface DistrictRiskResponse {
  classification: string;
  district_boundaries_available: boolean;
  district_boundary_count: number;
  districts_with_data_count?: number;
  horizon_hours?: number;
  districts: DistrictRiskDistrict[];
  geojson: {
    type: "FeatureCollection";
    features: DistrictGeoJsonFeature[];
  };
  zones: Record<"green" | "yellow" | "orange" | "red" | "grey", string>;
  source: string;
  demographic_summary?: {
    source: string;
    dataset: string;
    data_year: number;
    spatial_resolution: string;
    is_modelled_estimate: boolean;
    available_count: number;
    failed_count: number;
    pending_count: number;
    retrieved_at: string | null;
  };
  retrieved_at: string | null;
  limitations: string[];
}

export interface DistrictRiskDistrict {
  district_id: string;
  district_iso: string;
  district_name: string;
  risk_zone: "GREEN" | "YELLOW" | "ORANGE" | "RED" | "GREY";
  risk_category?: string;
  risk_label: string;
  temperature: number | null;
  relative_humidity: number | null;
  heat_index_c?: number | null;
  risk_score?: number | null;
  forecast_timestamp?: string | null;
  horizon_hours?: number;
  source: string | null;
  source_url: string | null;
  retrieved_at: string | null;
  spatial_method?: string | null;
  sample_point_count?: number;
  valid_sample_count?: number;
  data_quality?: string;
  data_status: "AVAILABLE" | "UNAVAILABLE";
  demographics?: DistrictDemographics | null;
}

export interface DistrictGeoJsonFeature {
  type: "Feature";
  properties: {
    shapeID: string;
    shapeName: string;
    shapeISO: string;
  };
  geometry: {
    type: "Polygon" | "MultiPolygon";
    coordinates: number[][][] | number[][][][];
  };
}

export interface AssessmentInputSnapshot {
  provider: string | null;
  data_class: string | null;
  location: string | null;
  spatial_resolution: string | null;
  retrieved_at: string | null;
  quality_status: string | null;
  scenario_id: string | null;
  scenario_name: string | null;
  observations: WeatherObservation[];
}

export interface AssessmentArea {
  id: number;
  area_name: string;
  area_type?: string | null;
  city_name: string;
}

export interface AssessmentIndicator {
  indicator_code: string;
  source_observation_id?: number | null;
  input_value_numeric: string | null;
  input_value_text: string | null;
  normalized_value: string | null;
  weight_used: string | null;
  contribution: string | null;
  quality_status: string;
  explanation: string;
}

export interface AppliedRecommendation {
  id: number;
  rule_code: string | null;
  title: string | null;
  priority: string | null;
  recommendation_text: string | null;
  rule_version_applied: string | null;
  trigger_explanation: string;
  created_at: string;
  content_snapshot_available: boolean;
}

export interface Assessment {
  id: number;
  area: AssessmentArea;
  status: string;
  score_type: string;
  score: string | null;
  risk_category: string | null;
  category_is_provisional: boolean;
  data_coverage: string | null;
  data_class: string;
  method_version: string;
  configuration_version: string;
  configuration_snapshot: Record<string, unknown> & {
    input_snapshot?: AssessmentInputSnapshot;
  };
  run_at: string;
  indicators: AssessmentIndicator[];
  recommendations: AppliedRecommendation[];
  warnings: string[];
}

export interface DataSource {
  id: number;
  source_name: string;
  owner_name: string;
  approval_status: string;
  created_at: string;
  dataset_count: number;
}

export interface DataReadinessSource {
  id: number;
  name: string;
  owner: string;
  status: string;
  official_url: string | null;
  licence_terms: string | null;
  active_dataset_count: number;
}

export interface DataReadinessIngestion {
  id: number;
  status: string;
  operation: string;
  source?: string;
  area?: string;
  completed_at: string | null;
  records_created: number;
}

export interface DataReadinessArea {
  area_id: number;
  area_name: string;
  city_name: string;
  area_type: string | null;
  assessment_ready: boolean;
  available_indicators: string[];
  missing_indicators: string[];
  freshness_status: string;
  observation_age_days: number | null;
  readiness_reasons: string[];
}

export interface DataReadinessResponse {
  generated_at: string;
  sources: DataReadinessSource[];
  available_indicators: string[];
  assessment_eligible_indicators: string[];
  available_forecast_indicators: string[];
  required_indicators: string[];
  areas: DataReadinessArea[];
  area_count: number;
  assessment_ready_area_count: number;
  freshness: Record<string, number>;
  missing_indicator_counts: Record<string, number>;
  latest_observation_timestamp: string | null;
  latest_observation_period_end: string | null;
  last_ingestion: DataReadinessIngestion | null;
  last_successful_ingestion: DataReadinessIngestion | null;
  failed_ingestion_run_count: number;
  latest_failed_ingestion_runs: {
    id: number;
    source: string;
    area: string;
    operation: string;
    completed_at: string | null;
    error_code: string | null;
    message: string;
  }[];
  invalid_observation_count: number;
  geographic_coverage: {
    area_count: number;
    point_area_count: number;
    district_boundary_count: number;
    district_coverage_available: boolean;
  };
}

export interface AdminDataSource extends DataSource {
  official_url: string | null;
  licence_terms: string | null;
}

export interface Dataset {
  id: number;
  dataset_name: string;
  source_name: string;
  data_class: string;
  spatial_resolution: string;
  published_at: string | null;
  coverage_start: string | null;
  coverage_end: string | null;
  retrieved_at: string;
  is_active: boolean;
  assessment_eligible: boolean;
}

export interface AdminDataset extends Dataset {
  source: number;
  source_approval_status: string;
  file_hash: string | null;
  transformation_notes: string | null;
}

export interface IndicatorObservation {
  id: number;
  area_name: string;
  city_name: string;
  dataset_name: string;
  data_class: string;
  indicator_code: string;
  period_start: string;
  period_end: string;
  source_record_id: string | null;
  retrieved_at: string | null;
  raw_value_numeric: string | null;
  raw_value_text: string | null;
  raw_unit: string | null;
  quality_status: string;
}

export interface AdminIndicatorObservation extends IndicatorObservation {
  area: number;
  dataset: number;
  notes: string | null;
}

export interface InventoryFilters {
  search?: string;
  approval_status?: string;
  source_id?: number;
  data_class?: string;
  is_active?: boolean;
  area_id?: number;
  indicator_code?: string;
  dataset_id?: number;
  quality_status?: string;
  period_start?: string;
  period_end?: string;
}

export interface DataSourceWrite {
  source_name: string;
  owner_name: string;
  official_url: string | null;
  licence_terms: string | null;
  approval_status: "PENDING" | "APPROVED" | "REJECTED";
}

export interface DatasetWrite {
  source: number;
  dataset_name: string;
  data_class: "observed" | "derived" | "illustrative";
  spatial_resolution: string;
  published_at: string | null;
  coverage_start: string | null;
  coverage_end: string | null;
  retrieved_at: string;
  file_hash: string | null;
  transformation_notes: string | null;
  is_active: boolean;
  assessment_eligible: boolean;
}

export interface ObservationWrite {
  area: number;
  dataset: number;
  indicator_code: string;
  period_start: string;
  period_end: string;
  raw_value_numeric: string | null;
  raw_value_text: string | null;
  raw_unit: string | null;
  quality_status: string;
  notes: string | null;
}

export interface RecommendationRule {
  id: number;
  rule_code: string;
  title: string;
  condition_config: Record<string, unknown>;
  recommendation_text: string;
  priority: string;
  version: string;
}

export interface AppliedRecommendationsResponse {
  assessment_id: number;
  results: AppliedRecommendation[];
}

export interface AssessmentRequest {
  area_id: number;
  source: "observations" | "demo";
  scenario?: string;
  assessment_mode?: "current" | "historical";
  observation_date?: string;
}

export interface DistrictMetaOption {
  district_id: string;
  district_name: string;
  district_iso: string;
  state_name: string;
  centroid_lat: number | null;
  centroid_lon: number | null;
  sample_point_count: number;
  forecast_available: boolean;
  demographic_status: string;
  ground_observation_ready: boolean;
}

export interface DistrictAssessmentMetaResponse {
  states: { name: string; district_count: number }[];
  selected_state: string;
  boundary_source: string;
  districts: DistrictMetaOption[];
}

export interface DistrictAssessmentPreviewResponse {
  state_name: string;
  district_id: string;
  district_name: string;
  district_iso: string;
  centroid_lat: number | null;
  centroid_lon: number | null;
  horizon_hours: number;
  forecast_preview: {
    status: string;
    data_class: string;
    data_coverage: number;
    data_quality: string;
    temperature_c: number | null;
    apparent_temperature_c: number | null;
    relative_humidity_percent: number | null;
    wind_speed_kmh: number | null;
    heat_index_c: number | null;
    risk_zone: string;
    risk_category: string;
    risk_score: number | null;
    weather_source: string;
    weather_timestamp: string | null;
    weather_retrieved_at: string | null;
    spatial_method: string;
    sample_point_count: number;
    valid_sample_count: number;
  };
  demographics: {
    status: string;
    source: string;
    data_year: number;
    retrieved_at: string | null;
    total_population: number | null;
    population_density: number | null;
    children_population: number | null;
    working_age_population: number | null;
    elderly_population: number | null;
    children_percentage: number | null;
    working_age_percentage: number | null;
    elderly_percentage: number | null;
    vulnerable_percentage: number | null;
  };
  readiness: {
    forecast_ready: boolean;
    historical_ready: boolean;
    observational_ready: boolean;
    observational_reason?: string | null;
  };
}

export interface DistrictAssessmentRecord {
  id: number;
  state_name: string;
  district_id: string;
  district_name: string;
  district_iso: string;
  assessment_mode: "forecast" | "historical" | "observational";
  horizon_hours: number | null;
  observation_date: string | null;
  status: "SCORED" | "INSUFFICIENT_DATA";
  method_version: string;
  data_class: string;
  data_coverage: string | null;
  data_quality: string;
  environmental_heat_hazard: {
    temperature_c: number | null;
    apparent_temperature_c: number | null;
    relative_humidity_percent: number | null;
    wind_speed_kmh: number | null;
    heat_index_c: number | null;
    risk_score: number | null;
    risk_zone: string;
    risk_category: string;
    weather_source: string;
    weather_timestamp: string | null;
    weather_retrieved_at: string | null;
    spatial_method: string;
    sample_point_count: number;
    valid_sample_count: number;
  };
  human_vulnerability: {
    status: string;
    population_density: number | null;
    total_population: number | null;
    children_population: number | null;
    working_age_population: number | null;
    elderly_population: number | null;
    children_percentage: number | null;
    working_age_percentage: number | null;
    elderly_percentage: number | null;
    vulnerable_percentage: number | null;
    source: string;
    data_year: number | null;
    retrieved_at: string | null;
    separation_note: string;
  };
  recommendations: {
    priority: string;
    title: string;
    recommendation_text: string;
  }[];
  warnings: string[];
  readiness_details: Record<string, unknown>;
  run_at: string;
}

export interface DistrictAssessmentRequest {
  state_name: string;
  district_id: string;
  assessment_mode: "forecast" | "historical" | "observational";
  horizon_hours?: 24 | 48 | 72;
  observation_date?: string;
}

export interface AuthUser {
  id: number;
  username: string;
  email: string;
  role: string;
}

interface CsrfResponse {
  csrfToken: string;
}

interface AuthResponse {
  user: AuthUser;
  csrfToken: string;
}

interface RegistrationResponse {
  user: AuthUser;
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number | null,
    readonly code: string | null = null,
    readonly details: unknown = null,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function errorMessage(payload: unknown): string | null {
  if (!isRecord(payload) || !isRecord(payload.error)) {
    return isRecord(payload) && typeof payload.error === "string"
      ? payload.error
      : null;
  }
  return typeof payload.error.message === "string"
    ? payload.error.message
    : null;
}

function errorCode(payload: unknown): string | null {
  if (!isRecord(payload) || !isRecord(payload.error)) {
    return null;
  }
  return typeof payload.error.code === "string" ? payload.error.code : null;
}

function errorDetails(payload: unknown): unknown {
  if (!isRecord(payload) || !isRecord(payload.error)) {
    return isRecord(payload) ? payload : null;
  }
  return payload.error.details ?? null;
}

function httpErrorMessage(status: number, message: string | null): string {
  switch (status) {
    case 401:
      return "Authentication is required or the supplied credentials were rejected. Check your backend username and password.";
    case 403:
      return "The backend denied this request. Check account permissions and, if using a session, CSRF configuration.";
    case 404:
      return message ?? "The requested resource was not found.";
    case 422:
      return message
        ? `This assessment source or configuration is unavailable: ${message}`
        : "This assessment source or configuration is unavailable.";
    case 503:
      return message
        ? `The backend service is temporarily unavailable: ${message}`
        : "The backend service is temporarily unavailable. Please retry.";
    default:
      return message ?? `The backend returned HTTP ${status}.`;
  }
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      credentials: "include",
      headers: {
        Accept: "application/json",
        ...init.headers,
      },
    });
  } catch {
    throw new ApiError(
      "Network request failed. Check that the backend is running, VITE_API_BASE_URL is correct, and the frontend origin is allowed by backend CORS.",
      null,
      "NETWORK_ERROR",
    );
  }

  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    if (!response.ok) {
      throw new ApiError(
        httpErrorMessage(response.status, null),
        response.status,
      );
    }
    throw new ApiError(
      "The backend returned an invalid JSON response.",
      response.status,
      "INVALID_RESPONSE",
    );
  }

  if (!response.ok) {
    throw new ApiError(
      httpErrorMessage(response.status, errorMessage(payload)),
      response.status,
      errorCode(payload),
      errorDetails(payload),
    );
  }

  return payload as T;
}

function pageQuery(page: number, pageSize: number): string {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return `?${params.toString()}`;
}

async function getAllPages<T>(path: string): Promise<PaginatedResponse<T>> {
  const firstPage = await request<PaginatedResponse<T>>(
    `${path}${pageQuery(1, 100)}`,
  );
  const results = [...firstPage.results];
  let page = 1;
  let currentPage = firstPage;

  while (currentPage.next) {
    page += 1;
    currentPage = await request<PaginatedResponse<T>>(
      `${path}${pageQuery(page, 100)}`,
    );
    results.push(...currentPage.results);
  }

  return { ...firstPage, next: null, previous: null, results };
}

export function checkBackendHealth(): Promise<HealthResponse> {
  return request("/health/");
}

export function getCsrfToken(): Promise<CsrfResponse> {
  return request("/auth/csrf/");
}

export function login(
  username: string,
  password: string,
  csrfToken: string,
): Promise<AuthResponse> {
  return request("/auth/login/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify({ username, password }),
  });
}

export async function register(
  username: string,
  email: string,
  password: string,
  confirmPassword: string,
): Promise<RegistrationResponse> {
  const { csrfToken } = await getCsrfToken();
  return request("/auth/register/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify({
      username,
      email,
      password,
      confirm_password: confirmPassword,
    }),
  });
}

export function getCurrentUser(): Promise<{ user: AuthUser }> {
  return request("/auth/me/");
}

export async function logout(csrfToken?: string): Promise<{ detail: string }> {
  const token = csrfToken ?? (await getCsrfToken()).csrfToken;
  return request("/auth/logout/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": token,
    },
    body: "{}",
  });
}

export function getCities(): Promise<PaginatedResponse<City>> {
  return getAllPages("/cities/");
}

export function getAreas(cityId: number): Promise<PaginatedResponse<Area>> {
  return getAllPages(`/cities/${cityId}/areas/`);
}

export function getArea(areaId: number): Promise<Area> {
  return request<Area>(`/areas/${areaId}/`);
}

export interface AreaComparisonResult {
  area: Area;
  latest_assessment: Assessment | null;
}

export interface AreaComparisonResponse {
  comparison_count: number;
  results: AreaComparisonResult[];
  vulnerability_ranking: {
    rank: number;
    area_id: number;
    area_name: string;
    score: string | null;
    risk_category: string | null;
  }[];
  caveats: string;
}

export function compareAreas(areaIds: number[]): Promise<AreaComparisonResponse> {
  const ids = areaIds.join(",");
  return request<AreaComparisonResponse>(`/areas/compare/?area_ids=${ids}`);
}

export function getWeather(
  location: string,
  scenario = "standard",
): Promise<WeatherResponse> {
  const params = new URLSearchParams({ location, scenario });
  return request(`/weather/?${params.toString()}`);
}

export function getAreaWeather(
  areaId: number,
  options: { includeHistorical?: boolean } = {},
): Promise<WeatherResponse> {
  const params = new URLSearchParams({ area_id: String(areaId) });
  if (options.includeHistorical) {
    params.set("include_historical", "1");
  }
  return request(`/weather/?${params.toString()}`);
}

export function getForecastRisk(areaId: number): Promise<ForecastRiskResponse> {
  return request(`/forecast-risk/${areaId}/`);
}

export function getDistrictRisk(horizon: 24 | 48 | 72 = 24): Promise<DistrictRiskResponse> {
  return request(`/district-risk/?horizon=${horizon}`);
}

export function createAssessment(
  assessment: AssessmentRequest,
  csrfToken: string,
  idempotencyKey?: string,
): Promise<Assessment> {
  return request("/assessments/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
      ...(idempotencyKey ? { "Idempotency-Key": idempotencyKey } : {}),
    },
    body: JSON.stringify(assessment),
  });
}

export function getAssessmentHistory(
  areaId: number,
  page = 1,
): Promise<PaginatedResponse<Assessment>> {
  const params = new URLSearchParams({
    area_id: String(areaId),
    page: String(page),
    page_size: "20",
  });
  return request(`/assessments/?${params.toString()}`);
}

export function getAssessments(
  page = 1,
  pageSize = 20,
): Promise<PaginatedResponse<Assessment>> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  return request(`/assessments/?${params.toString()}`);
}

export function getAllAssessments(): Promise<PaginatedResponse<Assessment>> {
  return getAllPages("/assessments/");
}

export function getAssessmentDetail(
  assessmentId: number,
): Promise<Assessment> {
  return request(`/assessments/${assessmentId}/`);
}

export function getDistrictAssessmentMeta(
  state = "Uttar Pradesh",
): Promise<DistrictAssessmentMetaResponse> {
  const params = new URLSearchParams({ state });
  return request(`/district-assessments/meta/?${params.toString()}`);
}

export function getDistrictAssessmentPreview(
  districtId: string,
  horizon: 24 | 48 | 72 = 24,
): Promise<DistrictAssessmentPreviewResponse> {
  const params = new URLSearchParams({
    district_id: districtId,
    horizon: String(horizon),
  });
  return request(`/district-assessments/preview/?${params.toString()}`);
}

export function getDistrictAssessments(
  page = 1,
  pageSize = 20,
  districtId?: string,
): Promise<PaginatedResponse<DistrictAssessmentRecord>> {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (districtId) params.set("district_id", districtId);
  return request(`/district-assessments/?${params.toString()}`);
}

export function createDistrictAssessment(
  payload: DistrictAssessmentRequest,
  csrfToken: string,
): Promise<DistrictAssessmentRecord> {
  return request("/district-assessments/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify(payload),
  });
}

export function getDistrictAssessmentDetail(
  id: number,
): Promise<DistrictAssessmentRecord> {
  return request(`/district-assessments/${id}/`);
}

export function assessmentExportUrl(
  assessmentId: number,
  format: "csv" | "html" = "csv",
): string {
  const params = new URLSearchParams({ format });
  return `${API_BASE_URL}/assessments/${assessmentId}/export/?${params.toString()}`;
}

export function districtAssessmentExportUrl(
  districtAssessmentId: number,
  format: "csv" | "html" = "csv",
): string {
  const params = new URLSearchParams({ format });
  return `${API_BASE_URL}/district-assessments/${districtAssessmentId}/export/?${params.toString()}`;
}

export function areaSummaryExportUrl(
  areaId: number,
  format: "csv" | "html" = "csv",
): string {
  const params = new URLSearchParams({ format });
  return `${API_BASE_URL}/areas/${areaId}/export/?${params.toString()}`;
}

export async function downloadAreaSummary(
  areaId: number,
  format: "csv" | "html",
): Promise<void> {
  let response: Response;
  try {
    response = await fetch(areaSummaryExportUrl(areaId, format), {
      credentials: "include",
      headers: {
        Accept: format === "csv" ? "text/csv" : "text/html",
      },
    });
  } catch {
    throw new ApiError(
      "Could not connect to download the area summary.",
      null,
      "NETWORK_ERROR",
    );
  }

  if (!response.ok) {
    let payload: unknown = null;
    try {
      payload = await response.json();
    } catch {
      // Use the status-based message when the server does not return JSON.
    }
    throw new ApiError(
      httpErrorMessage(response.status, errorMessage(payload)),
      response.status,
      errorCode(payload),
      errorDetails(payload),
    );
  }

  const blob = await response.blob();
  const objectUrl = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = objectUrl;
  anchor.download = `heatshield-area-${areaId}-summary.${format}`;
  anchor.hidden = true;
  document.body.appendChild(anchor);
  try {
    anchor.click();
  } finally {
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(objectUrl), 0);
  }
}

export function getRecommendationRules(): Promise<{
  results: RecommendationRule[];
}> {
  return request("/assessments/recommendation-rules/");
}

export function getAppliedRecommendations(
  assessmentId: number,
): Promise<AppliedRecommendationsResponse> {
  return request(`/assessments/${assessmentId}/recommendations/`);
}

export function getAreaList(): Promise<PaginatedResponse<Area>> {
  return getAllPages("/areas/");
}

export function getDataSources(
  page = 1,
  pageSize = 20,
  filters: InventoryFilters = {},
): Promise<PaginatedResponse<DataSource>> {
  return request(`/data-sources/${inventoryQuery(page, pageSize, filters)}`);
}

export function getDataReadiness(): Promise<DataReadinessResponse> {
  return request("/data-readiness/");
}

export function getDatasets(
  page = 1,
  pageSize = 20,
  filters: InventoryFilters = {},
): Promise<PaginatedResponse<Dataset>> {
  return request(`/datasets/${inventoryQuery(page, pageSize, filters)}`);
}

export function getIndicatorObservations(
  page = 1,
  pageSize = 20,
  filters: InventoryFilters = {},
): Promise<PaginatedResponse<IndicatorObservation>> {
  return request(`/observations/${inventoryQuery(page, pageSize, filters)}`);
}

function inventoryQuery(
  page: number,
  pageSize: number,
  filters: InventoryFilters,
) {
  const params = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined && value !== "") params.set(key, String(value));
  }
  return `?${params.toString()}`;
}

export function getAdminDataSources(
  page = 1,
  filters: InventoryFilters = {},
  pageSize = 20,
) {
  return request<PaginatedResponse<AdminDataSource>>(
    `/admin/data-sources/${inventoryQuery(page, pageSize, filters)}`,
  );
}

export function getAdminDatasets(
  page = 1,
  filters: InventoryFilters = {},
  pageSize = 20,
) {
  return request<PaginatedResponse<AdminDataset>>(
    `/admin/datasets/${inventoryQuery(page, pageSize, filters)}`,
  );
}

export function getAdminObservations(
  page = 1,
  filters: InventoryFilters = {},
) {
  return request<PaginatedResponse<AdminIndicatorObservation>>(
    `/admin/observations/${inventoryQuery(page, 20, filters)}`,
  );
}

export function getAdminAreas() {
  return getAllPages<Area>("/admin/areas/");
}

export async function getAllAdminDataSources(filters: InventoryFilters = {}) {
  return getAllAdminPages<AdminDataSource>("/admin/data-sources/", filters);
}

export async function getAllAdminDatasets(filters: InventoryFilters = {}) {
  return getAllAdminPages<AdminDataset>("/admin/datasets/", filters);
}

async function getAllAdminPages<T>(
  path: string,
  filters: InventoryFilters,
): Promise<PaginatedResponse<T>> {
  const firstUrl = `${path}${inventoryQuery(1, 100, filters)}`;
  const firstPage = await request<PaginatedResponse<T>>(firstUrl);
  const results = [...firstPage.results];
  let page = 1;
  let currentPage = firstPage;
  while (currentPage.next) {
    page += 1;
    currentPage = await request<PaginatedResponse<T>>(
      `${path}${inventoryQuery(page, 100, filters)}`,
    );
    results.push(...currentPage.results);
  }
  return { ...firstPage, next: null, previous: null, results };
}

async function adminWrite<T>(
  path: string,
  method: "POST" | "PATCH",
  payload: unknown,
): Promise<T> {
  const { csrfToken } = await getCsrfToken();
  return request<T>(path, {
    method,
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify(payload),
  });
}

export function saveAdminDataSource(
  payload: DataSourceWrite,
  id?: number,
) {
  return adminWrite<AdminDataSource>(
    id ? `/admin/data-sources/${id}/` : "/admin/data-sources/",
    id ? "PATCH" : "POST",
    payload,
  );
}

export function saveAdminDataset(payload: DatasetWrite, id?: number) {
  return adminWrite<AdminDataset>(
    id ? `/admin/datasets/${id}/` : "/admin/datasets/",
    id ? "PATCH" : "POST",
    payload,
  );
}

export function saveAdminObservation(
  payload: ObservationWrite,
  id?: number,
) {
  return adminWrite<AdminIndicatorObservation>(
    id ? `/admin/observations/${id}/` : "/admin/observations/",
    id ? "PATCH" : "POST",
    payload,
  );
}

export interface LocationsMonitoringTimelinePoint {
  valid_at: string;
  temperature_c: number | null;
  apparent_temperature_c: number | null;
  relative_humidity_percent: number | null;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  wind_direction_compass: string | null;
  precipitation_mm: number | null;
  weather_code: number | null;
  weather_condition: string | null;
}

export interface LocationMonitoringDistrict {
  district_id: string;
  district_name: string;
  district_iso: string;
  state_name: string;
  centroid_lat: number | null;
  centroid_lon: number | null;
  freshness_status: "FRESH" | "STALE" | "MISSING";
  data_status: "AVAILABLE" | "UNAVAILABLE";
  data_class: string;
  weather_source: string;
  weather_timestamp: string | null;
  retrieved_at: string | null;
  spatial_method: string;
  sample_point_count: number;
  valid_sample_count: number;
  weather: {
    temperature_c: number | null;
    apparent_temperature_c: number | null;
    relative_humidity_percent: number | null;
    wind_speed_kmh: number | null;
    wind_direction_deg: number | null;
    wind_direction_compass: string | null;
    precipitation_mm: number | null;
    weather_code: number | null;
    weather_condition: string | null;
    heat_index_c: number | null;
  };
  heat_risk: {
    risk_zone: "GREEN" | "YELLOW" | "ORANGE" | "RED" | "GREY";
    risk_category: string;
    heat_index_24h_peak_c: number | null;
    peak_temperature_24h_c: number | null;
    peak_timestamp_24h: string | null;
  };
  demographics: DistrictDemographics;
  latest_assessment: {
    id: number;
    status: string;
    assessment_mode: string;
    risk_zone: string;
    risk_category: string;
    run_at: string;
  } | null;
}

export interface LocationsMonitoringResponse {
  state_name: string;
  district_count: number;
  fresh_districts_count: number;
  stale_districts_count: number;
  missing_districts_count: number;
  overall_freshness: "FRESH" | "STALE" | "MISSING";
  weather_source: string;
  weather_retrieved_at: string | null;
  boundary_metadata: Record<string, string>;
  selected_district_id: string | null;
  selected_forecast_timeline: LocationsMonitoringTimelinePoint[];
  selected_ground_observations: {
    status: string;
    data_class: string;
    note: string;
  };
  data_classification_notices: {
    forecast: string;
    reanalysis: string;
    ground_observations: string;
    demographics: string;
    radar: string;
  };
  districts: LocationMonitoringDistrict[];
  timelines: Record<string, LocationsMonitoringTimelinePoint[]>;
  geojson: {
    type: "FeatureCollection";
    features: DistrictGeoJsonFeature[];
  };
}

export interface LocationsWeatherRefreshResponse {
  refreshed: boolean;
  reason: string;
  retrieved_at: string | null;
  cooldown_active: boolean;
}

export interface RainViewerRadarFrame {
  time: number;
  timestamp: string;
  path: string;
  tile_url_template: string | null;
}

export interface RainViewerRadarResponse {
  status: "available" | "unavailable";
  source: string;
  api_url: string;
  is_precipitation_radar: boolean;
  is_heat_risk_radar: boolean;
  nowcast_available: boolean;
  nowcast_note: string;
  max_zoom: number;
  color_scheme: number;
  color_scheme_name?: string;
  options: string;
  host: string | null;
  generated_at: string | null;
  retrieved_at: string;
  frames: RainViewerRadarFrame[];
  up_coverage: {
    zoom_checked: number;
    tiles_checked: number;
    tiles_ok: number;
    tiles_with_echoes: number;
    coverage_status: "ECHOES_DETECTED" | "CLEAR_OR_LIMITED_COVERAGE" | "UNAVAILABLE";
    note: string;
    verified_sample_tile_urls: string[];
  };
  error: string | null;
  attribution: {
    label: string;
    url: string;
  };
}

export function getLocationsMonitoring(districtId?: string) {
  const query = districtId ? `?district_id=${encodeURIComponent(districtId)}` : "";
  return request<LocationsMonitoringResponse>(`/locations/monitoring/${query}`);
}

export async function refreshLocationsWeather(force = true) {
  const { csrfToken } = await getCsrfToken();
  return request<LocationsWeatherRefreshResponse>("/locations/monitoring/refresh/", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-CSRFToken": csrfToken,
    },
    body: JSON.stringify({ force }),
  });
}

export function getLocationsRadar(refresh = false) {
  return request<RainViewerRadarResponse>(`/locations/radar/${refresh ? "?refresh=1" : ""}`);
}
