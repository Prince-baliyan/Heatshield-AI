# HeatShield AI — College Demonstration Guide

Practical runbook for demonstrating the **HeatShield AI** urban heat decision-support prototype locally.

---

## 1. Project Introduction

HeatShield AI is a full-stack web application prototype that evaluates relative urban heat vulnerability across configured local analysis areas and presents transparent, rule-based awareness recommendations.

- **Four Data & Result Distinctions:**
  - **Synthetic demonstration data (`illustrative`):** Curated weather scenarios served by `GET /api/v1/weather/` (`standard`, `hot_humid`, `moderate`, `heavy_rainfall`, `hot_dry`). Tagged `ILLUSTRATIVE_NOT_OBSERVED` / `illustrative`.
  - **Historical / reanalysis-derived weather data (`derived`):** Records ingested from the Open-Meteo historical archive via `import_open_meteo` (24-hour daily means from ERA5/grid reanalysis, not direct weather-station sensors).
  - **Genuine provider ground-station observations (`observed`):** External agency station feeds (such as IMD); `WEATHER_DATA_PROVIDER=imd` is **not implemented** and intentionally returns HTTP `400`.
  - **Illustrative scoring results:** Computed `0–100` vulnerability scores (`25–45 °C` temperature, `30–90%` humidity, `0.70`/`0.30` weights, `100%` coverage gate) and `illustrative_*` categories are **provisional prototype formulas**, not clinically or epidemiologically validated predictions. Missing, stale, or out-of-bounds inputs return `INSUFFICIENT_DATA` (`score: null`) instead of zero.

---

## 2. Technology Stack

| Layer | Technology | Observed Prototype Stack |
|---|---|---|
| Backend | Python + Django + DRF | Python `3.12.3`, Django `5.2.19`, Django REST Framework `3.16.1` |
| Database | MySQL | MySQL Server `8.0.46`, `mysqlclient 2.3.2` (`utf8mb4`) |
| Frontend | React + TypeScript + Vite | React `19.3.1`, TypeScript `5.8.3`, Vite `7.3.8`, Tailwind CSS `4.3.5` |
| Auth & Exports | Session / CSRF + Templates | Django session cookies + `X-CSRFToken`, RFC 4180 CSV + `@media print` HTML report |
| Browser E2E (optional) | Chrome CDP + Node.js | Native Node.js `WebSocket` + Google Chrome headless CDP (`tests/e2e/`) |

---

## 3. Main Application Modules

### Backend (`backend/apps/`)
- `common`: Health check (`GET /api/v1/health/`) and settings/admin smoke tests.
- `authentication`: CSRF token issuance (`/api/v1/auth/csrf/`), student registration (`/api/v1/auth/register/`), session login/logout (`/api/v1/auth/login/`, `/api/v1/auth/logout/`), and `/api/v1/auth/me/`.
- `cities`: City/area models, representative point metadata, `compute_area_readiness()`, and multi-area comparison (`/api/v1/areas/compare/`).
- `datasets`: `DataSource` & `Dataset` provenance, source-approval validation, demo/IMD weather provider routing (`/api/v1/weather/`), Open-Meteo archive importer (`import_open_meteo`), read-only user inventory APIs, and staff-only `/api/v1/admin/*` APIs.
- `indicators`: `IndicatorObservation` model, city-vs-ward spatial resolution validation, and quality statuses.
- `assessments`: Deterministic scoring engine (`engine.py`), rule evaluator (`recommendations.py`), idempotent assessment persistence (`/api/v1/assessments/`), and CSV/HTML exports (`/api/v1/assessments/<id>/export/`).

### Frontend (`frontend/src/`)
- `App.tsx`: Pathname routing (`/`, `/login`, `/register`, `/app/*`).
- `auth/`: `AuthContext.tsx` and `AuthPage.tsx` (CSRF-protected login & student signup).
- `app/`: Overview (`DashboardOverview`), `AssessmentCreatePage`, `AssessmentAnalytics`, `AssessmentHistoryPage`, `AssessmentDetailPage`, `RecommendationsPage`, `LocationsPage`, `AreaComparisonPage`, `AdminDataManagement` (`AdminDataSourcesPage`, `AdminDatasetsPage`, `AdminObservationsPage`), and `ProfilePage`.
- `services/api.ts`: Centralized cookie/CSRF Fetch client and TypeScript API contracts.

---

## 4. Prerequisites

- Python `3.12+` with `venv` (`backend/.venv` already configured locally)
- Node.js `20+` / `22+` and `npm`
- MySQL Server `8.0` running on `127.0.0.1:3306`
- Optional for E2E scripts: Google Chrome / Chromium

---

## 5. Database Requirements & Baseline Seeding

Ensure MySQL is running and configure `backend/.env` from [backend/.env.example](file:///home/prince-balyan/Projects/HeatShield-AI/backend/.env.example) using environment variables:

- `DATABASE_NAME` (`heatshield_ai` for local development; `heatshield_ai_e2e` for isolated E2E runs)
- `DATABASE_USER` (e.g. `heatshield_dev`)
- `DATABASE_PASSWORD` (set in local `.env`; never commit or share)
- `DATABASE_HOST=127.0.0.1`, `DATABASE_PORT=3306`
- `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=True`

Apply migrations and verify baseline city, coordinates, and active recommendation rules:

```bash
cd backend
.venv/bin/python manage.py check
.venv/bin/python manage.py migrate
.venv/bin/python manage.py setup_demo_city
.venv/bin/python manage.py set_area_representative_point
.venv/bin/python manage.py setup_recommendation_rules
```

Optional: Import historical warm-season Open-Meteo archive data (e.g. `2026-06-15`) for Historical Assessment mode:

```bash
cd backend
.venv/bin/python manage.py import_open_meteo --date 2026-06-15
```

---

## 6. Startup Instructions

### Start Backend (`127.0.0.1:8000`)

Make sure your terminal does not have `DATABASE_NAME=heatshield_ai_e2e` exported (or unset it before starting so `backend/.env` selects `heatshield_ai`):

```bash
cd backend
unset DATABASE_NAME
.venv/bin/python manage.py runserver 127.0.0.1:8000
```

Verify database target (without displaying credentials) and check the active area catalog:

```bash
cd backend
unset DATABASE_NAME
.venv/bin/python -c "import os, django; os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings'); django.setup(); from django.db import connection; cur=connection.cursor(); cur.execute('SELECT DATABASE()'); print('Active DB:', cur.fetchone()[0])"
curl -s http://127.0.0.1:8000/api/v1/health/
curl -s http://127.0.0.1:8000/api/v1/areas/
```

Expected health output: `{"service":"HeatShield AI API","status":"ok","database":"ok"}`.

> [!WARNING]
> **Check for Pre-Existing `:8000` Server:** If `port 8000` is already running from an earlier E2E terminal, `curl -s http://127.0.0.1:8000/api/v1/areas/` may report `"AIR_TEMPERATURE is missing."` (`heatshield_ai_e2e`, `0` observations) instead of `heatshield_ai`'s `Open-Meteo` temperature reason (`18.40 °C`). Stop only that stale E2E server PID or start your backend cleanly after `unset DATABASE_NAME`.

### Start Frontend (`127.0.0.1:5173`)

Create `frontend/.env.local` from [frontend/.env.example](file:///home/prince-balyan/Projects/HeatShield-AI/frontend/.env.example) if not already present (`VITE_API_BASE_URL=/api/v1` and `VITE_API_PROXY_TARGET=http://127.0.0.1:8000`):

```bash
cd frontend
npm install   # only needed if node_modules is not installed
npm run dev
```

Open `http://127.0.0.1:5173` in your browser.

---

## 7. Demonstration Workflows

### A. Student Registration & Login Workflow
1. Open `http://127.0.0.1:5173/register` to register a student account (`username`, `email`, strong `password`, `confirm_password`). Submitting assigns the `Student` group via `POST /api/v1/auth/register/` and displays confirmation; submitting the same username/email again demonstrates duplicate validation rejection.
2. Navigate to `/login` and sign in with your student credentials.
3. Confirm redirect to `/app` (Overview) and inspect `/app/profile` (`Role: Student`) and `/app/locations` (representative OSM point marker `28.996330, 77.706192` + Grid Radar toggle + polygon limitation banner).

### B. Admin Login Workflow
1. Create or ensure a staff account using Django's interactive CLI (choose your own local demo credentials):
   ```bash
   cd backend
   .venv/bin/python manage.py createsuperuser
   ```
2. Sign in at `http://127.0.0.1:5173/login`.
3. Confirm the sidebar displays **Data Management** (instead of **Data Catalog**) and `/app/profile` shows `Superuser` or `Staff`. Student accounts attempting `/api/v1/admin/*` receive HTTP `403 Forbidden`.

### C. Demo Assessment Workflow (`Illustrative`)
1. Go to `/app/assessments/new`.
2. Verify **City** = `Meerut, Uttar Pradesh` and **Area** = `Meerut City (city)`.
3. Keep **Assessment input source** = `Illustrative demo (Meerut city-level only)`.
4. Expand **Provider data preview** and test:
   - `standard` (`38 °C`, `55% RH`) or `hot_humid` (`39 °C`, `80% RH`) -> click **Create assessment** -> produces a `SCORED` result (`illustrative` badge, provisional score, triggered recommendations).
   - `hot_dry` (`42 °C`, `25% RH`) -> demonstrates intentional `INSUFFICIENT_DATA` rejection (`25% RH` is below the `[30, 90]%` bound).

### D. Historical & Stored Observation Assessment Workflow (`Stored Observations`)
1. On `/app/assessments/new`, switch **Assessment input source** to `Stored observations` and choose **Observation window**: `Current conditions` (`MAX_OBSERVATION_AGE_DAYS=7`) or `Historical case study` (`HISTORICAL_OBSERVATION_MAX_AGE_DAYS=365`).
2. **Important `heatshield_ai` data behavior:** The engine (`_latest_observation_inputs`) selects the single most recent active observation pair ordered by `-period_end`; arbitrary target-date lookup is not currently implemented. In the current `heatshield_ai` database, `Open-Meteo Daily Archive - Meerut City - 2026-11-18 to 2026-11-20` (`18.40 °C`, `73.00% RH`) is newer than `2026-06-15` (`30.10 °C`, `64.00% RH`). Because `18.40 °C` falls below the provisional `25.0 °C` lower bound (and after 7 days becomes stale in `current` mode), stored-observation assessments honestly return **`INSUFFICIENT_DATA`** (`score: null`) with an explanatory bound/age warning—proving the system never clips invalid inputs or invents scores.
3. **Honest fallback for live presentation:** Never alter or deactivate existing datasets just to manufacture a numeric score. Present the `INSUFFICIENT_DATA` stored-observation run as an intentional safety demonstration, and switch **Assessment input source** to `Illustrative demo` (`standard` or `hot_humid`) to walk through a complete `SCORED` assessment with recommendations.

*(For detailed startup/runtime fixes, see [COLLEGE_DEMO_TROUBLESHOOTING.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_TROUBLESHOOTING.md), and for the timed presentation walkthrough see [COLLEGE_DEMO_SCRIPT.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_SCRIPT.md).)*

### E. Assessment Detail & Export Workflow
1. Open any saved run from `/app/assessments` (`/app/assessments/<id>`).
2. Inspect Environmental Indicators, Assessment Summary, Indicator Contribution charts, collapsible **Indicator details** (source & period provenance), **Applied recommendations**, and Limitations.
3. Click **Export CSV** (`/api/v1/assessments/<id>/export/?format=csv`) or **Print / PDF Report** (`/api/v1/assessments/<id>/export/?format=html`). Both exports preserve `Data Class`, provenance, score/status, and decision-support disclaimers.

### F. Data Management Workflow (Staff / Admin)
1. **Data Sources (`/app/data-sources`):** Create or review sources (`PENDING` -> `APPROVED` -> `REJECTED`).
2. **Datasets (`/app/datasets`):** Create active datasets linked only to `APPROVED` sources (`Dataset.clean()` rejects active datasets with `PENDING`/`REJECTED` sources).
3. **Indicator Observations (`/app/observations`):** Add/edit valid measurements respecting unit checks (`degree_celsius`, `percent`, `mm`), `period_end >= period_start`, and city-vs-ward spatial resolution rules.
   - *Design note:* Delete actions are disabled on `/api/v1/admin/*` and in the React UI to preserve audit provenance. `RecommendationRule` CRUD and deletion are managed via Django Admin (`http://127.0.0.1:8000/admin/`).

---

## 8. Known Limitations & Disclosures

- **Provisional Scoring Only:** Bounds (`25–45 °C`, `30–90%`), weights (`0.70/0.30`), and thresholds (`33.33`/`66.67`) are unvalidated prototype parameters.
- **No Polygons / Single City Seeded:** Only `Meerut City` point coordinates exist; ward boundaries are never fabricated. Area Comparison (`/app/compare`) requires >= 2 areas before ranking activates.
- **Unimplemented External Provider:** Setting `WEATHER_DATA_PROVIDER=imd` intentionally returns HTTP `400` (`WEATHER_PROVIDER_UNAVAILABLE`).
- **Synthetic vs. Observed Integrity:** Stored records marked `data_class='observed'` follow the observed-data pipeline; verify source names/notes cleanly and keep test fixtures strictly in `heatshield_ai_e2e`.

---

## 9. Common Troubleshooting

| Symptom | Likely Cause & Fix |
|---|---|
| `CommandError` / MySQL connection refused (`2002`) | Start MySQL service (`sudo systemctl start mysql`) and verify `DATABASE_*` values in `backend/.env`. |
| `ImproperlyConfigured: DJANGO_SECRET_KEY...` | Set `DJANGO_SECRET_KEY` in `backend/.env` when `DJANGO_DEBUG=False`, or set `DJANGO_DEBUG=True` for local dev. |
| Browser 403 CSRF or CORS failure | Run Vite on `http://127.0.0.1:5173` (proxying `/api/v1` to `:8000`), or add your exact frontend origin to both `CORS_ALLOWED_ORIGINS` and `CSRF_TRUSTED_ORIGINS` in `backend/.env`. |
| Historical/Stored assessment returns `INSUFFICIENT_DATA` | Check `/app/locations` readiness reasons: either no active approved observations exist within `MAX_OBSERVATION_AGE_DAYS=7` (switch to `historical` mode for `2026-06-15`), periods do not align, or temperature `< 25.0 °C`. |
| Cannot create active dataset in UI or API (`400`) | Link the dataset to a `DataSource` whose `approval_status` is `APPROVED`. |
| HTTP `429 Too Many Requests` on `/login` | `auth_login` throttles at `5/minute` per IP/client in default local cache; wait 60 seconds before retrying. |
