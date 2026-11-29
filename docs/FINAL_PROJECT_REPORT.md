# HeatShield AI — Final Technical & College Submission Report

---

## 1. Title and Project Overview

**Project Title:** HeatShield AI — Evidence-Aware Urban Heat Decision-Support Prototype
**Team:** ByteForce | **Repository:** `HeatShield-AI` (`main` branch, base commit `5f327945511a38fc569bd66e32c2bacc3749711e`)

HeatShield AI is a full-stack web application prototype designed to evaluate relative heat vulnerability for configured urban areas using transparent, deterministic indicator scoring and curated public-awareness recommendation rules. Unlike black-box scoring dashboards, the platform enforces data provenance, preserves source classification (`observed`, `derived`, `illustrative`, `mixed`, `unavailable`), and refuses to fabricate scores or substitute zeros when required inputs are missing, stale, or out of bounds (`INSUFFICIENT_DATA`).

---

## 2. Abstract

Urban heat vulnerability varies across cities and seasons, yet decision-support tools often conflate demonstration samples, reanalysis archives, and local sensor measurements—or hide missing data behind opaque averages. HeatShield AI implements a Django REST Framework + MySQL 8.0 + React/TypeScript prototype that separates location identity, approved data sources, datasets, indicator observations, deterministic scoring, and snapshotted recommendations. Every assessment stores an immutable configuration snapshot (`weighted-relative-index-v1`) and rule snapshots at execution time, supports RFC 4180 CSV and printable HTML exports with provenance disclosures, and isolates user records behind Django session/CSRF authentication and role-based administrative controls. Software behavior has been verified across 220 Django unit/API tests, 11 Node/`esbuild` frontend tests, TypeScript/Vite production builds, and real-browser Chrome CDP end-to-end runs on an isolated E2E MySQL database (`heatshield_ai_e2e`). Scientific validation of weights/thresholds, ward-level geometry polygons, live station providers (such as IMD), and multi-worker production hosting remain explicitly deferred outside prototype scope.

---

## 3. Problem Statement

Municipal planners, researchers, and students exploring urban heat impact face three recurring software and data-integrity problems:
1. **Opaque risk indices:** Black-box scores rarely show which environmental inputs drove the number, how raw values were normalized, or which rule version produced a recommendation.
2. **Silent missing-data substitution:** Dashboards that treat `NULL`/missing measurements as `0`, clip out-of-range inputs silently, or mix unaligned dates create false confidence or artificially "low-risk" readings.
3. **Weak data provenance & demo leakage:** Prototype tools often mix synthetic demonstration fixtures with archived or observed weather data without preserving dataset approval gates or export-level provenance notices.

---

## 4. Objectives

1. Design a modular Django + DRF + MySQL backend with strict provenance (`DataSource` -> `Dataset` -> `IndicatorObservation`) and source-approval validation (`APPROVED` sources required for active datasets).
2. Implement a deterministic, reproducible `Decimal` vulnerability scoring engine (`weighted-relative-index-v1`) that supports `direct`/`inverse` indicator directions, `100%` minimum coverage gating, and explicit `INSUFFICIENT_DATA` handling.
3. Build a React + TypeScript + Tailwind workspace with CSRF/session authentication, role-based access (`Student` vs `Staff`/`Superuser`), readiness diagnostics, coordinate mapping without invented ward polygons, and CSV/printable HTML report exports.
4. Preserve auditability via per-run configuration snapshots, immutable recommendation snapshots, request idempotency (`Idempotency-Key`), and cross-user isolation (`404`).
5. Validate functional workflows through automated backend tests, frontend builds/component checks, and real-browser Chrome CDP E2E tests while documenting every methodological and deployment boundary honestly.

---

## 5. Scope

### In Scope (Implemented Prototype)
- Student registration, session/CSRF login & logout, role introspection (`/api/v1/auth/*`).
- Public city/area registry, OpenStreetMap populated-place coordinates (`Meerut City`), Grid Radar view, and readiness diagnostics (`compute_area_readiness`).
- Illustrative demo weather provider (`DemoWeatherProvider` with 5 curated Meerut scenarios).
- Historical archive importer (`import_open_meteo`) ingesting ERA5 reanalysis daily means (`data_class="derived"`).
- Deterministic scoring, persisted `AssessmentRun` / `AssessmentIndicator` / `AssessmentRecommendation` snapshots, recommendation rules (`setup_recommendation_rules`), multi-area comparison API, and CSV/HTML exports.
- Staff-only inventory management UI/API for `DataSource`, `Dataset`, and `IndicatorObservation`, plus Django `/admin/` for `RecommendationRule` CRUD.

### Out of Scope / Deferred
- Epidemiologically or clinically validated heat-health models, forecasts, or machine learning (`scikit-learn`/Pandas/NumPy deferred).
- Municipal/ward boundary polygons and Leaflet polygon overlays (`Area` uses optional point coordinates only).
- Verified live national weather agency integrations (`WEATHER_DATA_PROVIDER=imd` returns HTTP `400`).
- Arbitrary user-specified historical date queries (stored scoring currently evaluates the newest aligned active period within configured age limits).
- Production hosting (`gunicorn`/Nginx), HTTPS termination, Redis multi-worker cache, pinned backend lockfile, and formal WCAG/load audits.

---

## 6. Existing Problem and Proposed Solution

| Challenge | Existing / Naive Prototype Pitfall | HeatShield AI Prototype Solution |
|---|---|---|
| Missing or stale observations | Missing converted to `0` or old data shown as live | Returns `INSUFFICIENT_DATA`, `score: null`, `data_coverage < 100%`, and diagnostic warnings (`compute_area_readiness` + `score_inputs`) |
| Synthetic demo confusion | Sample numbers presented without disclaimers | Demo inputs tagged `data_class="illustrative"`, `ILLUSTRATIVE_NOT_OBSERVED`, UI orange banners, and HTML export warning banner |
| Unapproved data entering scoring | Any uploaded row affects outputs | `Dataset.clean()` + `DatasetAdminSerializer` enforce `APPROVED` `DataSource` for active datasets; scoring & readiness query filters re-verify |
| Rule edits altering history | Historical reports change wording retroactively | `AssessmentRun.configuration_snapshot` and `AssessmentRecommendation.rule_snapshot` freeze parameters & text at creation |
| Arbitrary client score spoofing | Frontend computes or posts score | Client submits `{ area_id, source, scenario | assessment_mode }` only; server computes scores authoritatively |

---

## 7. Technology Stack

Observed versions from `docs/TECH_STACK.md`, `backend/requirements.txt`, `backend/.venv`, and `frontend/package.json`:

| Layer | Technology | Observed Version / Role |
|---|---|---|
| Backend Language & Framework | Python, Django, Django REST Framework | Python `3.12.3`, Django `5.2.19`, DRF `3.16.1` |
| Database & Driver | MySQL Server, `mysqlclient` | MySQL `8.0.46` (`utf8mb4`), `mysqlclient 2.3.2` |
| Backend Utilities | `django-cors-headers`, `python-dotenv`, `requests` | `4.9.0`, `1.2.4`, `2.34.2` (importer uses stdlib `urllib.request`) |
| Frontend Language & UI | React, TypeScript, Tailwind CSS | React `19.3.1`, TypeScript `5.8.3` (strict), Tailwind `4.3.5` |
| Frontend Build & Dev Proxy | Vite, `@vitejs/plugin-react`, `@tailwindcss/vite` | Vite `7.3.8`, custom pathname routing (`App.tsx`), native Fetch API |
| Verification Tooling | Django `TestCase`/`APIClient`, Node `esbuild` runner, Chrome CDP | `manage.py test` (`220` tests), Node `v22.23.4` (`11` tests), Chrome CDP (`tests/e2e/`) |

---

## 8. System Architecture

HeatShield AI is organized as a **modular monolith** with a decoupled React TypeScript SPA communicating over REST JSON (`/api/v1/`) with Django + MySQL 8.0.

```mermaid
flowchart LR
    Browser["Browser Client (React 19 + TS)"] -->|"/api/v1/* (Vite proxy in dev)"| DRF["Django REST Framework API"]
    DRF --> Auth["Authentication & RBAC (Session / CSRF)"]
    DRF --> Readiness["Cities & Readiness Service"]
    DRF --> Engine["Deterministic Scoring & Rules Engine"]
    DRF --> Exports["CSV / Printable HTML Exporter"]
    Demo["DemoWeatherProvider (Illustrative)"] --> Engine
    CLI["Open-Meteo CLI Importer (urllib)"] --> MySQL[("MySQL 8.0 (heatshield_ai)")]
    Readiness --> MySQL
    Engine --> MySQL
    Exports --> MySQL
```

---

## 9. Module Descriptions

### Backend Apps (`backend/apps/`)
- **`common`:** Public `GET /api/v1/health/` DB connectivity endpoint, Django admin checks, and `SettingsConfigurationTests` verifying `STATIC_ROOT` and strict environment variable parsing.
- **`authentication`:** CSRF bootstrap (`/auth/csrf/`), strict-field `StudentRegistrationView` (`/auth/register/`, assigns `Student` group, `10/hour` throttle), `LoginView` (`/auth/login/`, `5/minute` throttle, rotates CSRF token), `LogoutView`, and `CurrentUserView` (`/auth/me/`).
- **`cities`:** `City` and `Area` models, documented Nominatim representative coordinates (`coordinates.py`), `compute_area_readiness()`, `AreaComparisonView`, and management commands (`setup_demo_city`, `set_area_representative_point`).
- **`datasets`:** `DataSource` and `Dataset` provenance models, model-level source-approval validation, `DemoWeatherProvider` / `IMDWeatherProvider` stub (`400`), Open-Meteo archive service & `import_open_meteo` CLI, authenticated read-only inventory views, and staff-only `AdminDataViewSet` endpoints.
- **`indicators`:** `IndicatorObservation` storage model with `Decimal(16,6)` raw values, `Period` natural uniqueness constraint, `MISSING` vs `0` semantics, and city-vs-ward spatial assignment validation.
- **`assessments`:** `ScoringConfiguration`, `score_inputs()`, `assess_area()`, `evaluate_and_store_recommendations()`, `AssessmentIdempotencyRecord`, user-scoped collection/detail/history/latest views, `RecommendationRuleListView`, and `AssessmentExportView` (formula-safe CSV & auto-escaped HTML template).

### Frontend Modules (`frontend/src/`)
- **`App.tsx` & `main.tsx`:** Pathname router (`/`, `/login`, `/register`, `/app/*`) with session guard (`ProtectedApplication`).
- **`auth/AuthContext.tsx` & `AuthPage.tsx`:** In-memory session state, registration/login forms, error surfacing, zero password persistence in browser storage.
- **`services/api.ts`:** Centralized cookie/CSRF-aware Fetch wrapper, pagination helpers, typed DTOs, and export URL builder.
- **`app/` Workspace Components:** `AppShell`, `AppUI`, `DashboardOverview`, `AssessmentCreatePage`, `AssessmentAnalytics`, `AssessmentHistoryPage`, `AssessmentDetailPage`, `RecommendationsPage`, `LocationsPage` (OSM iframe + Grid Radar), `AreaComparisonPage`, `AdminDataManagement` (`AdminDataSourcesPage`, `AdminDatasetsPage`, `AdminObservationsPage`), and `ProfilePage`.

---

## 10. Database Design and Major Entities

Schema implemented across Django migrations (`cities 0001`, `datasets 0001`, `indicators 0001–0002`, `assessments 0001–0004`, plus Django `auth`/`admin`/`sessions`):

```mermaid
erDiagram
    CITIES ||--o{ AREAS : contains
    DATA_SOURCES ||--o{ DATASETS : provides
    AREAS ||--o{ INDICATOR_OBSERVATIONS : has
    DATASETS ||--o{ INDICATOR_OBSERVATIONS : documents
    AREAS ||--o{ ASSESSMENT_RUNS : assessed_by
    USERS ||--o{ ASSESSMENT_RUNS : owns
    ASSESSMENT_RUNS ||--o{ ASSESSMENT_INDICATORS : explains
    ASSESSMENT_RUNS ||--o{ ASSESSMENT_RECOMMENDATIONS : produces
    RECOMMENDATION_RULES ||--o{ ASSESSMENT_RECOMMENDATIONS : triggers
    USERS ||--o{ ASSESSMENT_IDEMPOTENCY_RECORDS : owns
    ASSESSMENT_RUNS ||--o| ASSESSMENT_IDEMPOTENCY_RECORDS : records
```

Key integrity constraints (`docs/DATABASE.md`): unique city `(name, state_name, country_code)`, unique area `(city_id, area_name)`, unique observation key `(area_id, dataset_id, indicator_code, period_start, period_end)`, `on_delete=PROTECT` on `Area`, `Dataset`, `DataSource`, and `AssessmentRun.user`, and immutability guards on `AssessmentRun.configuration_snapshot` and `assessment_warnings` in `AssessmentRun.save()`.

---

## 11. API and Authentication Overview

All endpoints are served under `/api/v1/` (`docs/API_SPEC.md`). Mutations require an active CSRF cookie (`GET /api/v1/auth/csrf/`) sent via `X-CSRFToken` with `credentials: "include"`.

```mermaid
sequenceDiagram
    participant UI as React Client
    participant Auth as /api/v1/auth/
    participant Assess as /api/v1/assessments/

    UI->>Auth: GET /csrf/
    Auth-->>UI: Set-Cookie csrftoken + { csrfToken }
    UI->>Auth: POST /login/ (username, password, X-CSRFToken)
    Auth-->>UI: Set-Cookie sessionid + { user, csrfToken }
    UI->>Assess: POST /assessments/ (Idempotency-Key, X-CSRFToken, { area_id, source, ... })
    Assess-->>UI: 201 Created { id, status, score, data_class, indicators, recommendations, warnings }
```

- **Public endpoints:** `GET /health/`, `GET /weather/`, `GET /cities/`, `GET /areas/`, `GET /areas/{id}/`, `GET /cities/{id}/areas/`, `GET /areas/compare/` (returns readiness without user runs when anonymous), `GET /assessments/recommendation-rules/`.
- **Authenticated user endpoints:** `GET/POST /assessments/`, `GET /assessments/{id}/`, `GET /assessments/{id}/recommendations/`, `GET /assessments/{id}/export/?format=csv|html`, `GET /areas/{id}/assessments/`, `GET /areas/{id}/assessment/`, and read-only catalog `/data-sources/`, `/datasets/`, `/observations/`.
- **Staff/superuser endpoints (`IsHeatShieldAdmin`):** `GET /admin/areas/`, and `GET/POST/PUT/PATCH` on `/admin/data-sources/`, `/admin/datasets/`, and `/admin/observations/` (`DELETE` disabled `405`).

---

## 12. Assessment & Scoring Methodology

Implemented in [engine.py](file:///home/prince-balyan/Projects/HeatShield-AI/backend/apps/assessments/engine.py) (`method_version = "weighted-relative-index-v1"`):

```mermaid
flowchart TD
    Req["POST /api/v1/assessments/"] --> Source{"source?"}
    Source -->|"demo (Meerut city only)"| Demo["DemoWeatherProvider (LOW_CONFIDENCE illustrative)"]
    Source -->|"observations"| Obs["_latest_observation_inputs() (active + APPROVED source, excludes illustrative)"]
    Obs --> Fresh{"Within age limit? (7d current / 365d historical) & aligned periods?"}
    Fresh -->|No| Insuff["Status: INSUFFICIENT_DATA, score: null"]
    Demo --> Bounds
    Fresh -->|Yes| Bounds{"Values numeric, unit exact, & within bounds?"}
    Bounds -->|No| Insuff
    Bounds -->|Yes| Norm["z = (x - L) / (U - L); inverse: 1 - z"]
    Norm --> Score["Coverage = 100% -> Weighted score (0-100) + provisional category"]
    Score --> Snap["Persist AssessmentRun + Indicator & Rule Snapshots"]
    Insuff --> Snap
```

- **Configured Provisional Weather Indicators (`MVP_CONFIGURATION`):**
  - `AIR_TEMPERATURE` (`degree_celsius`): provisional bounds `[25, 45]`, weight `0.70`, direction `direct`
  - `RELATIVE_HUMIDITY` (`percent`): provisional bounds `[30, 90]`, weight `0.30`, direction `direct`
- **Normalization & Rounding:** `z = (value - lower_bound) / (upper_bound - lower_bound)` (`1 - z` if `direction == "inverse"`), `ROUND_HALF_UP`, no out-of-bounds clipping (out-of-range inputs become `INVALID` and trigger `INSUFFICIENT_DATA`).
- **Coverage & Categories:** Requires `100.00%` of configured weight (`minimum_coverage = 100.00`). Provisional labels: `< 33.33` -> `illustrative_low`, `< 66.67` -> `illustrative_moderate`, `>= 66.67` -> `illustrative_high`.
- **Important Method Limitation:** Scoring weights, bounds, and thresholds are unvalidated prototype parameters; `score` is a relative index, **not** a trained ML prediction, temperature forecast, or probability of heat illness/mortality.

---

## 13. Data Sources and Data Classification

- **`illustrative`:** Synthetic scenarios generated by `DemoWeatherProvider` (`standard`, `hot_humid`, `moderate`, `heavy_rainfall`, `hot_dry`). Clearly labelled in API warnings, `AssessmentAnalytics`, CSV exports, and the HTML `.illustrative-banner`.
- **`derived`:** Reanalysis/model-derived historical archive rows ingested by `import_open_meteo` from Open-Meteo (`temperature_2m_mean`, `relative_humidity_2m_mean`, `data_class="derived"`), explicitly documented as not direct local weather stations.
- **`observed`:** Stored records marked `data_class="observed"`. **Structural limitation:** `Dataset.data_class="observed"` indicates participation in the stored-observation workflow rather than proving an external sensor origin; no `is_synthetic` column exists on `DataSource`/`Dataset`. Synthetic E2E fixtures must stay isolated in `heatshield_ai_e2e` and be cleaned up after test runs.
- **`mixed` / `unavailable`:** Persisted when multiple eligible classes contribute or when no eligible indicators qualify (`INSUFFICIENT_DATA`).

---

## 14. Security and Access Control

- **Authentication & RBAC:** Session authentication with CSRF checks on registration, login, logout, assessment creation, and admin writes. Public `/auth/register/` strictly strips unexpected fields (`StrictInputSerializer`) and creates `Student`-group users only (`is_staff=False, is_superuser=False`). Staff admin APIs check `IsHeatShieldAdmin` (`is_staff or is_superuser`).
- **Tenant / User Isolation:** Non-staff users can list, retrieve, compare, and export only their own `AssessmentRun` records (accessing another user's run returns HTTP `404`).
- **Injection & XSS Protections:** Printable HTML exports auto-escape user/city/indicator/rule strings via Django templates (verified by XSS payload tests); CSV exports neutralize formula prefixes (`=`, `+`, `-`, `@`, `\t`, `\r`) while preserving valid signed numbers.
- **Deployment Controls (`config/settings.py`):** `DJANGO_DEBUG=False` fails closed if `DJANGO_SECRET_KEY` is missing or a default placeholder, defaults `SESSION_COOKIE_SECURE` and `CSRF_COOKIE_SECURE` to `True`, validates non-negative integers via `_parse_non_negative_int_env`, and sets `STATIC_ROOT = BASE_DIR / "staticfiles"`. Multi-worker throttling (`auth_login` `5/minute`, `auth_register` `10/hour`) requires replacing default `LocMemCache` with Redis in multi-worker production deployments.

---

## 15. Testing and Verification Results

| Test Layer | Scope & Environment | Observed Evidence | Limitations |
|---|---|---|---|
| **Backend Automated Suite** | `manage.py check`, `makemigrations --check --dry-run`, `manage.py test -v 2` on ephemeral `test_heatshield_ai` | **220/220 tests passing** (Part 7 run: readiness alignment, `ACTIVE` city filtering, `Dataset.clean()` approval, provider error envelope, idempotency, XSS/CSV safety, HTML `Data Class` & provenance, `SettingsConfigurationTests`) | Runs against isolated test DB; does not validate real-world health/heat thresholds |
| **Frontend Build & Unit/Static Tests** | `npm run typecheck`, `npm run build`, `npm test` (`run_component_tests.mjs`) | **`tsc -b` exit 0; Vite built 56 modules; 11/11 tests passing** (SSR `renderToStaticMarkup`, `area_type` null safety, `retrieved_at` timezone conversion, `standard`/form validation, mocked `fetch` `api.ts`) | Uses static rendering + mocked `fetch`, not mounted-DOM `jsdom`/React Testing Library event simulation |
| **Browser E2E (Parts 5 & 6)** | Chrome headless CDP against dedicated `heatshield_ai_e2e` MySQL DB (`run_browser_test.js` + `run_extended_browser_test.js`) | **7/7 Part 5 steps + 6/6 Part 6 scenarios passed** (Login, Locations/OSM/Radar, Demo `SCORED`, Historical `observed` `SCORED`, Registration + duplicate + `403`, Admin AuthZ, React & Django Admin CRUD, Cross-user `404` isolation, CSV/HTML `200`) | Executed in Parts 5–6 prior to Part 7's minimal HTML export template/context addition and Part 8–10 documentation updates (not re-run in Parts 7–10 to avoid mutating DB) |

---

## 16. Demonstration Workflow

Detailed presentation and troubleshooting runbooks are provided in:
- [docs/COLLEGE_DEMO_GUIDE.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_GUIDE.md)
- [docs/COLLEGE_DEMO_SCRIPT.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_SCRIPT.md)
- [docs/COLLEGE_DEMO_TROUBLESHOOTING.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_TROUBLESHOOTING.md)

**Verified Database Distinctions for Live Demo:**
- Development database `heatshield_ai` holds Meerut City (`28.996330, 77.706192`), `4` active rules, `1` approved source (`Open-Meteo Weather API`), `3` active datasets (`2026-06-15`, `2026-11-18..20`, plus `2026-11-24..30` metadata), and `8` derived observations. Because active `2026-11-20` observations (`18.40 °C`) are newest and fall below `[25, 45] °C`, stored-observation assessments demonstrate honest `INSUFFICIENT_DATA` rejection while `demo` mode (`standard` / `hot_humid`) demonstrates full `SCORED` calculation and `hot_dry` demonstrates out-of-bounds `INSUFFICIENT_DATA`.
- E2E database `heatshield_ai_e2e` is reserved solely for automated E2E testing; presenters must ensure `:8000` is started cleanly (`unset DATABASE_NAME`) against `heatshield_ai`.

---

## 17. Limitations

1. **Unvalidated provisional parameters:** Weights (`0.70`/`0.30`), bounds (`25–45 °C` vs daily mean `temperature_2m_mean`), and thresholds (`33.33`/`66.67`) are demonstration values only.
2. **Cool-season incompatibility:** Daily mean Meerut temperatures (`18.0–18.4 °C`) safely yield `INSUFFICIENT_DATA`; historical mode picks the latest `-period_end` without arbitrary date selection.
3. **Geography:** City-level Meerut coordinate only; no ward boundaries/polygons and only 1 active area (so `/app/compare` shows its single-area empty state).
4. **Providers & Ingestion:** No live weather-station feed (`WEATHER_DATA_PROVIDER=imd` returns `400`); Open-Meteo imports are manual CLI runs.
5. **Data Model & Deployment:** No `is_synthetic` column on `DataSource`/`Dataset`; REST `DELETE` is absent by design; no Redis cache, live HTTPS/WSGI hosting, pinned backend lockfile, or accessibility/load benchmark has been run.

---

## 18. Future Enhancements

1. Epidemiological calibration of bounds, weights, and multi-hazard indicators (`HEAT_EXPOSURE`, `VEGETATION`, `BUILT_DENSITY`, `SOCIAL_SENSITIVITY`) using verified multi-season outcome data.
2. Explicit `is_synthetic` schema flag on `DataSource`/`Dataset` to enforce strict separation between synthetic test data and verified real observations.
3. Optional target-date / dataset selection for `assessment_mode="historical"` assessments.
4. Verified municipal/ward GeoJSON boundary ingestion paired with Leaflet interactive polygon layers and additional cities/wards to activate `/app/compare`.
5. Production deployment with WSGI/ASGI, Nginx HTTPS/HSTS + `staticfiles`, Redis shared cache for throttling, pinned `requirements.txt` lockfile, automated Celery/cron ingestion, and mounted-DOM RTL tests.

---

## 19. Conclusion

HeatShield AI delivers a well-structured, transparent academic prototype that cleanly separates verified data provenance, deterministic vulnerability computation, snapshotted recommendations, and user-scoped exports across Django, MySQL, and React/TypeScript. By refusing to fabricate missing data, clip invalid temperatures, invent geographic boundaries, or disguise illustrative scenarios as real observations, the system establishes a reliable engineering baseline suitable for college demonstration while transparently documenting the scientific and infrastructure steps required before production deployment.

---

## 20. References & Documentation Sources

- [README.md](file:///home/prince-balyan/Projects/HeatShield-AI/README.md) — Project overview and top-level setup
- [docs/ARCHITECTURE.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/ARCHITECTURE.md) & [docs/TECH_STACK.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/TECH_STACK.md)
- [docs/DATABASE.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/DATABASE.md) & [docs/DATA_DICTIONARY.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/DATA_DICTIONARY.md)
- [docs/API_SPEC.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/API_SPEC.md) & [docs/RISK_SCORING.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/RISK_SCORING.md)
- [docs/DEPLOYMENT.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/DEPLOYMENT.md) & [docs/KNOWN_LIMITATIONS.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/KNOWN_LIMITATIONS.md)
- [docs/COLLEGE_DEMO_GUIDE.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_GUIDE.md), [docs/COLLEGE_DEMO_SCRIPT.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_SCRIPT.md), & [docs/COLLEGE_DEMO_TROUBLESHOOTING.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_TROUBLESHOOTING.md)
- [docs/TASK_BREAKDOWN.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/TASK_BREAKDOWN.md), [docs/TEST_STRATEGY.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/TEST_STRATEGY.md), & [tests/e2e/README.md](file:///home/prince-balyan/Projects/HeatShield-AI/tests/e2e/README.md)
