# HeatShield AI

**Evidence-Aware Urban Heat Decision-Support Prototype**
*(Hackathon Track: AI-Powered Hyperlocal Heat Impact Intelligence & Response Platform)*
**Team:** ByteForce | **Target demo:** 28 November 2026

## What it does

HeatShield AI is a decision-support prototype to assess and compare heat-related vulnerability across supported local areas. It combines verified environmental data and deterministic indicator normalization to produce a transparent relative assessment and rule-based response suggestions.

> [!NOTE]
> **AI & ML Architecture Notice:**
> - **Current System:** Uses transparent, deterministic indicator-based scoring (weighted relative index) and a rule-based expert recommendation engine.
> - **No Synthetic Inference / Black-Box ML:** There are no trained neural networks, predictive black-box ML models, or ungrounded generative LLM components in the assessment path.
> - **Honest Boundary:** It is not a weather forecasting service or a clinically validated heat-health prediction system. Machine learning models are deferred until labelled epidemiological outcomes and representative validation data exist (see `docs/AI_METHODOLOGY.md`).

## Intended demo workflow

1. Select a supported city and area.
2. View the area's relative assessment on a map/dashboard.
3. Inspect the indicators contributing to the assessment.
4. Review data coverage and quality notes.
5. View suggested local response actions.
6. Compare areas or export a simple report only if time and verified data permit.

## Implemented technology

- Frontend: React 19, TypeScript, Vite, Tailwind CSS (custom pathname routing)
- Map: OpenStreetMap representative point embed + Grid Radar toggle (`Leaflet` / polygon maps remain deferred)
- Backend: Python 3.12, Django 5.2, Django REST Framework 3.16
- Database: MySQL 8.0 (`mysqlclient`)
- Risk & recommendation engine: deterministic `Decimal` weighted relative index + JSON rule evaluator (Pandas, NumPy, and ML models remain deferred)

Exact observed versions are recorded in `docs/TECH_STACK.md`.

## Repository structure

```text
HeatShield-AI/
├── README.md
├── DOCUMENTATION_BLUEPRINT.md
├── .gitignore
├── docs/
├── frontend/
├── backend/
├── data/fixtures/
└── tests/e2e/
```

## Start here

Read `docs/DOCUMENTATION_BLUEPRINT.md`, `docs/PROJECT_OVERVIEW.md`, `docs/PRD.md`, `docs/SRS.md`, `docs/MVP_SCOPE.md`, and `docs/KNOWN_LIMITATIONS.md`.

## Accuracy rules

- Label synthetic, sample or illustrative data.
- Do not present an indicator score as measured temperature or probability of illness/death.
- Show missing/stale data and uncertainty.
- Treat recommendations as decision support.
- Do not claim a city is supported until its data coverage is checked.

## Current status

The Django backend provides session/CSRF authentication, user-scoped persisted assessments, a deterministic provisional weather index (`direct` and `inverse` direction support), snapshotted rule-based recommendations, CSV and HTML/print report exports (with HTML escaping and CSV formula neutralization), multi-area comparison, authenticated read-only and staff-only data inventory APIs, and an idempotent Open-Meteo archive importer (`python manage.py import_open_meteo`).

The React + TypeScript frontend provides a public landing page (`/`), login/registration (`/login`, `/register`), and a protected workspace (`/app/*`) covering overview analytics, assessment creation (`demo` illustrative scenarios including `standard` and `observations` in `current` or `historical` mode), assessment detail/export, locations & OSM point marker readiness, area comparison, data catalog/admin management, and profile activity.

**Important data & methodology limitations:**
- The assessment bounds (`25–45 °C` air temperature, `30–90%` humidity), `0.70/0.30` weights, `100%` minimum coverage, and category cut-offs are provisional and not scientifically validated.
- Stored Open-Meteo archive imports ingest daily 24-hour mean temperature (`temperature_2m_mean`); winter daily means (e.g., `18.4 °C` in late November in Meerut) fall below the `25.0 °C` lower bound and safely produce `INSUFFICIENT_DATA` rather than clipping. Note that `assessment_mode="historical"` extends the maximum age window (`365` days) while still selecting the single latest active observation period by `-period_end` (arbitrary historical date filtering is not implemented), so stored assessments continue returning `INSUFFICIENT_DATA` whenever the latest active period is below `25.0 °C`.
- The `hot_dry` demo scenario intentionally uses `25%` relative humidity (below the `30%` bound) to demonstrate `INSUFFICIENT_DATA` handling.
- Only city-level Meerut (`Meerut City`, representative OSM point `28.996330, 77.706192`) is configured; no ward boundaries or polygons exist. See `docs/RISK_SCORING.md`, `docs/API_SPEC.md`, and `docs/KNOWN_LIMITATIONS.md`.

To configure or verify the repeatable city-level demo location and rules:

```bash
cd backend
.venv/bin/python manage.py setup_demo_city
.venv/bin/python manage.py set_area_representative_point
.venv/bin/python manage.py setup_recommendation_rules
```

For local setup and automated verification commands, see `backend/README.md`, `frontend/README.md`, `docs/DEPLOYMENT.md`, and `tests/e2e/README.md`.

```bash
# Backend checks & tests (from backend/)
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test -v 2

# Frontend typecheck, build & tests (from frontend/)
npm run typecheck && npm run build && npm test
```
