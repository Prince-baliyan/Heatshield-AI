# HeatShield AI — Timed College Demonstration Script (~12 Minutes)

Step-by-step live presentation guide using actual HeatShield AI routes, UI labels, and verified behavior. Ensure the backend (`127.0.0.1:8000` pointing to `heatshield_ai`, not `heatshield_ai_e2e`) and Vite frontend (`127.0.0.1:5173`) are running cleanly before starting (see [COLLEGE_DEMO_GUIDE.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_GUIDE.md)):

```bash
# Terminal 1 (Backend on heatshield_ai):
cd /home/prince-balyan/Projects/HeatShield-AI/backend
unset DATABASE_NAME
.venv/bin/python manage.py check
.venv/bin/python manage.py runserver 127.0.0.1:8000

# Terminal 2 (Frontend on :5173):
cd /home/prince-balyan/Projects/HeatShield-AI/frontend
npm run dev
```

Confirm DB readiness cleanly without printing credentials:
- Run `curl -s http://127.0.0.1:8000/api/v1/areas/` — if `readiness_reasons` reports `AIR_TEMPERATURE is missing.` instead of `AIR_TEMPERATURE (18.400000 degree_celsius) is outside provisional normalization bounds...`, an already-running `:8000` server may be connected to the empty `heatshield_ai_e2e` database rather than `heatshield_ai`.

---

## Step 1 — Project Introduction (1 Minute)
- **Open:** `http://127.0.0.1:5173/` (Public Landing Page).
- **Click / Interact:** Scroll briefly through **HeroSection**, **AboutSection**, **CapabilitiesSection**, **HowItWorksSection**, and **MethodologySection**.
- **Expected Result:** Clean overview of the HeatShield AI Urban Heat Decision-Support Prototype, showing deterministic transparency principles and explicit prototype notices.
- **Explain to Reviewer:**
  - *"HeatShield AI is a full-stack decision-support prototype for hyperlocal heat-vulnerability assessment. Instead of using opaque black-box ML on unlabelled health data, every score is calculated by a deterministic Python `Decimal` engine, preserves full input provenance, and refuses to guess when data is missing or out of bounds (`INSUFFICIENT_DATA`)."*
- **If Something Fails:** If port `5173` does not load, check Terminal 2 (`cd frontend && npm run dev`) or consult [COLLEGE_DEMO_TROUBLESHOOTING.md](file:///home/prince-balyan/Projects/HeatShield-AI/docs/COLLEGE_DEMO_TROUBLESHOOTING.md).

---

## Step 2 — Technology Stack & Architecture (1 Minute)
- **Stay on:** `/` (landing page Methodology / Capabilities) or briefly show Terminal 1 health check (`curl -s http://127.0.0.1:8000/api/v1/health/`).
- **Expected Result:** `{"service":"HeatShield AI API","status":"ok","database":"ok"}`.
- **Explain to Reviewer:**
  - Frontend: React 19, TypeScript, Vite, Tailwind CSS with a centralized CSRF/session Fetch client (`frontend/src/services/api.ts`).
  - Backend: Python 3.12, Django 5.2, Django REST Framework 3.16 across six modular apps (`common`, `authentication`, `cities`, `datasets`, `indicators`, `assessments`).
  - Database: MySQL 8.0 storing cities, representative coordinates, approved sources, datasets, indicator observations, immutable configuration snapshots, and versioned recommendation snapshots.

---

## Step 3 — Login and Registration (1 Minute)
- **Open:** `http://127.0.0.1:5173/register` (optional live signup) -> then `http://127.0.0.1:5173/login`.
- **Click / Enter:**
  - Optionally show `/register` form (`Username`, `Email`, `Password`, `Confirm password`, `Create account` button) or sign in directly at `/login` with your prepared student account credentials.
  - Click **Sign in**.
- **Expected Result:** Redirects to `http://127.0.0.1:5173/app` after fetching `GET /api/v1/auth/csrf/` and posting `POST /api/v1/auth/login/` with session cookie + `X-CSRFToken`. Sidebar shows **Workspace** and **Data Catalog** (not **Data Management**).
- **Explain to Reviewer:**
  - *"Authentication uses Django server-side session cookies and strict CSRF token protection—passwords are never stored in browser `localStorage`. Registered users default to the least-privilege `Student` role, and assessment history is strictly user-scoped (`404` for another student's runs)."*
- **If Something Fails:** On HTTP `401`, re-check student username/password; on `429`, wait 60 seconds (`auth_login` is throttled at `5/minute`).

---

## Step 4 — Student Dashboard Overview (1 Minute)
- **Open:** `http://127.0.0.1:5173/app` (already here after login).
- **Click / Review:** Inspect the summary cards and **Data readiness** card (`Cities and areas`, `Assessment records`, `Data sources`, `Datasets and observations`).
- **Expected Result:** Displays your student's persisted assessment count, `1 cities · 1 areas`, `1 configured` source (`Open-Meteo Weather API`), and active dataset/observation counts from read-only authenticated APIs.
- **Explain to Reviewer:**
  - *"The student overview dynamically queries the Django API and separates read-only catalog inspection from administrative mutation routes."*
- **If Something Fails:** If counts show `0 datasets · 0 observations`, verify `Runserver` is connected to `heatshield_ai` (not `heatshield_ai_e2e`).

---

## Step 5 — Location and Readiness Status (1 Minute)
- **Open:** Click **Locations** in sidebar (`/app/locations`).
- **Click / Review:**
  - Inspect summary cards (`Locations & Map Readiness`, `1` area, `Meerut City`).
  - Inspect the embedded **OpenStreetMap** marker (`28.996330° N, 77.706192° E`).
  - Click **Grid Radar** toggle button, then click **Map View** back.
  - Point out the amber limitation banner (`Ward boundaries and polygons are never invented`) and readiness table (`NOT READY` reason, e.g., latest daily mean temperature `18.4 °C` below provisional `25.0 °C` bound).
- **Expected Result:** Map renders coordinate marker cleanly, Grid Radar toggles smoothly, and `compute_area_readiness()` lists exact human-readable readiness reasons.
- **Explain to Reviewer:**
  - *"HeatShield AI only plots verified populated-place coordinates (`Meerut City` via OpenStreetMap Nominatim) and refuses to invent fake ward boundaries or polygons. It also runs an automatic pre-flight readiness check on indicator freshness, period alignment, and normalization bounds."*
- **If Something Fails:** If OSM tiles do not load due to offline demo Wi-Fi, click **Grid Radar** to display the offline coordinate radar cleanly!

---

## Step 6 — Demo & Stored-Data Assessments (2 Minutes)
- **Open:** Click **New assessment** in sidebar (`/app/assessments/new`).
- **Click / Enter (Run 1 — Scored Demo):**
  1. Confirm **1. Choose a location**: `Meerut, Uttar Pradesh` / `Meerut City (city)`.
  2. Expand **2. Preview provider data** (`Provider data preview`).
  3. Select **Synthetic demo scenario** = `Hot and humid` (`39 °C`, `80 % RH`) or `Standard illustration` (`38 °C`, `55 % RH`).
  4. Under **3. Submit to the backend**, keep **Assessment input source** = `Illustrative demo (Meerut city-level only)` and click **Create assessment**.
- **Expected Result:** Renders status `SCORED`, orange **`ILLUSTRATIVE DATA`** badge, `"Synthetic demonstration data — not a measured weather observation."` banner, numeric score (`74` for `hot_humid`; `58` for `standard`), `100%` coverage, indicator breakdown, and triggered recommendations.
- **Click / Enter (Run 2 — Out-of-Bounds Boundary Check):**
  1. Switch **Synthetic demo scenario** to `Hot and dry (25% RH — demonstrates INSUFFICIENT_DATA boundary)`.
  2. Click **Create assessment**.
- **Expected Result:** Displays `INSUFFICIENT_DATA`, `Score unavailable`, and *"Missing data is not evidence of low risk."* (because `25%` RH falls outside `[30, 90]%`). *(Note: Switching input source to `Stored observations` with current `heatshield_ai` data dated `2026-11-20` at `18.4 °C` likewise returns `INSUFFICIENT_DATA` cleanly rather than inventing a low-risk score.)*
- **Explain to Reviewer:**
  - *"Every demo run is transparently tagged `illustrative`. And notice how out-of-bounds values (`25%` RH or `18.4 °C` winter mean) trigger `INSUFFICIENT_DATA` instead of silent clipping or `0` substitution."*
- **If Something Fails:** If `Create assessment` button is disabled, ensure `Provider data preview` finished loading (`Illustrative` badge visible) and `Meerut City (city)` is selected.

---

## Step 7 — Assessment Details & Recommendations (1 Minute)
- **Open:** Click **Open saved assessment** at the bottom of the result panel (or open **Assessments** `/app/assessments` -> click your new run `/app/assessments/<id>`). Also glance at **Recommendations** (`/app/recommendations`).
- **Click / Review:**
  - Expand one row under **Indicator details** to show `Normalized value`, `Contribution`, `Data source`, `Data class`, and `Observation period`.
  - Point out **Applied recommendations** (`HIGH_TEMPERATURE_AWARENESS`, `HUMIDITY_COMFORT_AWARENESS`, etc.) with `Why this appeared:` trigger explanation and rule version badge (`Version 1.0.0`).
- **Explain to Reviewer:**
  - *"Saved assessments snapshot both the scoring configuration and the rule text at creation time (`rule_snapshot`). Even if an admin edits a rule later, historical assessments stay reproducible and immutable."*

---

## Step 8 — CSV and Printable HTML Exports (1 Minute)
- **Stay on:** `/app/assessments/<id>` detail page.
- **Click:**
  1. Click **Export CSV** -> downloads `heatshield-assessment-<id>.csv`.
  2. Click **Print / PDF Report** -> opens standalone report at `/api/v1/assessments/<id>/export/?format=html` in a new tab.
- **Expected Result:**
  - CSV file contains structured score, `Data Class`, provenance (`Explanation`), recommendations, and disclaimers (plus formula-injection protection).
  - HTML report displays `Data Class`, an **Illustrative Demonstration Data** banner (for demo runs), indicator `Provenance & Explanation`, disclaimers, and **Print / Save as PDF** button (`@media print`).
- **If Something Fails:** Ensure popup blockers are not blocking the new tab for HTML export, or open `/api/v1/assessments/<id>/export/?format=html` directly in the current tab.

---

## Step 9 — Admin Data Management (2 Minutes)
- **Open:** Sign out via account menu (`Sign out`) -> sign in at `/login` using your pre-created admin/staff account.
- **Click / Review:**
  1. Show that the sidebar now displays **Data Management**.
  2. Open **Data Sources** (`/app/data-sources`) -> show summary cards (`Total sources`, `Approved`, `Pending`, `Rejected`), `Open-Meteo Weather API` (`APPROVED`), and open **Add Data Source** modal to demonstrate approval status workflow (click **Cancel** if not creating test clutter).
  3. Open **Datasets** (`/app/datasets`) -> point out that **Add dataset** only allows `APPROVED` data sources in the dropdown (`Dataset.clean()` enforces source approval at model, serializer, and admin layers) and preserves timezone-accurate `retrieved_at` timestamps.
  4. Open **Indicator Observations** (`/app/observations`) -> show stored Open-Meteo `derived` records (`AIR_TEMPERATURE`, `RELATIVE_HUMIDITY`, `VALID`), explaining that delete controls are disabled in REST/React to protect data provenance (while `RecommendationRule` CRUD + deletion is available in Django `/admin/`).
- **If Something Fails:** If `/app/data-sources` shows a read-only table without **Add Data Source**, verify you signed in with a `staff` or `superuser` account (`check /app/profile`).

---

## Step 10 — Limitations & Conclusion (1 Minute)
- **Explain to Reviewer:**
  - **Methodology Honesty:** Provisional `25–45 °C` / `30–90%` bounds, `0.70/0.30` weights, and `illustrative_*` labels are prototype heuristics pending scientific/epidemiological validation.
  - **Geographic & Ingestion Scope:** Single city-level point (`Meerut City`, no invented ward polygons), manual CLI historical archive ingestion (`import_open_meteo`), and explicit `400` rejection for unimplemented `imd` provider.
  - **Verification Evidence:** Verified across `220` Django automated tests, `tsc -b` + `vite build`, `11` frontend static/logic/mocked-fetch tests, and Chrome CDP real-browser E2E suites (`run_browser_test.js` + `run_extended_browser_test.js`) on an isolated MySQL test database (`heatshield_ai_e2e`).
- **Close:** Invite questions and optionally click through `/app/profile` or `http://127.0.0.1:8000/admin/` if asked about auditability.
