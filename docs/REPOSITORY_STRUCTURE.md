
# HeatShield AI — Repository Structure

**Status:** Aligned with implemented MVP workspace.

## 1. Current repository structure

The following structure reflects files and directories verified in the current repository. Generated files (`frontend/dist`, `staticfiles/`), virtual environments (`.venv`), `node_modules/`, and local `.env` / `.sql` artifacts are excluded.

```text
HeatShield-AI/
├── backend/
│   ├── apps/
│   │   ├── assessments/
│   │   │   ├── management/commands/
│   │   │   ├── migrations/
│   │   │   └── templates/assessments/
│   │   ├── authentication/
│   │   ├── cities/
│   │   │   ├── management/commands/
│   │   │   └── migrations/
│   │   ├── common/
│   │   ├── datasets/
│   │   │   ├── management/commands/
│   │   │   ├── migrations/
│   │   │   ├── providers/
│   │   │   └── services/
│   │   └── indicators/
│   │       └── migrations/
│   ├── config/
│   │   ├── settings.py
│   │   ├── urls.py
│   │   ├── asgi.py
│   │   └── wsgi.py
│   ├── manage.py
│   ├── requirements.txt
│   ├── README.md
│   └── .env.example
├── frontend/
│   ├── scripts/
│   │   └── run_component_tests.mjs
│   ├── src/
│   │   ├── app/
│   │   ├── auth/
│   │   ├── components/
│   │   │   ├── layout/
│   │   │   ├── sections/
│   │   │   └── ui/
│   │   ├── services/
│   │   │   └── api.ts
│   │   ├── App.tsx
│   │   ├── main.tsx
│   │   └── styles.css
│   ├── tests/
│   │   ├── component_states.test.tsx
│   │   └── interactive_behavior.test.tsx
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── tsconfig.json
│   ├── tsconfig.app.json
│   ├── tsconfig.node.json
│   ├── vite.config.ts
│   └── .env.example
├── data/
│   └── fixtures/
├── docs/
│   ├── COLLEGE_DEMO_GUIDE.md
│   ├── COLLEGE_DEMO_SCRIPT.md
│   └── COLLEGE_DEMO_TROUBLESHOOTING.md   (plus architecture, API, DB, deployment, and test docs)
├── tests/
│   └── e2e/
│       ├── README.md
│       ├── part6_fixtures.py
│       ├── run_browser_test.js
│       └── run_extended_browser_test.js
├── DOCUMENTATION_BLUEPRINT.md
├── .gitignore
└── README.md
```

## 2. Selected architecture

The project follows a modular monolith architecture:

- Backend: Django and Django REST Framework.
- Database: MySQL Server 8.0 (`mysqlclient`).
- Frontend: React, TypeScript, Vite and Tailwind CSS.
- API: REST endpoints under `/api/v1/`.
- Database connection: Environment-based configuration (`backend/.env`).
- Local development: Separate frontend (`127.0.0.1:5173`) and backend (`127.0.0.1:8000`) processes.

Do not introduce microservices for the MVP.

## 3. Backend app responsibilities

- `common`: Health endpoint (`GET /api/v1/health/`) and settings/admin verification tests.
- `authentication`: CSRF, student registration, session login/logout, and `/auth/me/`.
- `cities`: City/area registry, representative coordinates, readiness diagnostics, and area comparison.
- `datasets`: Data source/dataset provenance, demo/IMD weather provider routing, Open-Meteo importer, inventory and staff admin APIs.
- `indicators`: Indicator observations, spatial resolution guards, and quality statuses.
- `assessments`: Deterministic scoring engine, rule-based recommendations, assessment persistence/idempotency, and CSV/HTML report exports.

## 4. Frontend responsibilities

- `App.tsx` & `main.tsx`: Entry point and custom pathname routing (`/`, `/login`, `/register`, `/app/*`).
- `auth/`: `AuthContext` session restoration and `AuthPage` login/registration forms.
- `app/`: Protected workspace (`DashboardOverview`, `AssessmentCreatePage`, `AssessmentAnalytics`, `AssessmentHistoryPage`, `AssessmentDetailPage`, `RecommendationsPage`, `LocationsPage`, `AreaComparisonPage`, `AdminDataManagement`, `ProfilePage`).
- `components/`: Public landing sections, layout shell, and shared UI primitives.
- `services/api.ts`: Centralized cookie/CSRF-aware Fetch API client and TypeScript contracts.

## 5. Deferred structure

Directories not yet created (introduce only when justified by future tasks):

```text
data/
├── raw/
└── processed/
```

## 6. Repository rules

- Keep backend and frontend dependency manifests separate.
- Commit `frontend/package-lock.json`.
- Keep passwords, secret keys and local environment files out of Git.
- Keep `.env.example` files limited to safe placeholder values.
- Do not commit local database files or restricted datasets.
- Synthetic fixtures must be clearly labelled.
- Do not commit generated files, virtual environments or dependency directories.
- Keep the root README as the primary setup entry point.

## 7. Structure change control

Update this document whenever the actual repository structure or architecture changes.

Before adding new directories, identify the implementation task that requires them. Avoid creating empty folders solely for appearance.
