# PRD Gap Analysis — HeatShield-AI

## 1. Audit purpose, scope and method

This document is Part 5 of a read-only PRD compliance audit. It divides the findings from `docs/PRD_COMPLIANCE_MATRIX.md` into five categories:

- **A. Not Implemented** — features completely missing from the original PRD.
- **B. Partially Implemented** — features where some requirements are present but others are incomplete.
- **C. Incorrect Implementation** — features that exist but behave differently from the PRD.
- **D. Unverified** — features that cannot be confirmed using the available code and test evidence.
- **E. Additional Features** — functionality implemented that was not required by the original PRD.

**Authoritative PRD:** `/home/prince-balyan/Projects/HeatShield-AI/docs/PRD.md` (unmodified; identical mirror at `.kilo/worktrees/safe-aquarius/docs/PRD.md`).

**Requirement inventory (18 total):** FR-001…FR-011 (functional), NFR-001…NFR-004 (non-functional), UI-001…UI-002 (UI), SEC-001 (security).

**Overall result:** 14 PASS, 4 PARTIAL, 0 FAIL, 0 NOT IMPLEMENTED, 0 UNVERIFIED → ≈ 88.9% implementation completion.

No source code, database, migration, environment file, backup, or Git history was modified during this audit.

---

## A. Not Implemented

**Finding: None.**

Every functional requirement in the PRD (FR-001…FR-011) has at least an implementation, including the two stretch features (FR-010 comparison and FR-011 report export). There is no PRD requirement with zero implementation.

| Requirement ID | Original PRD expectation | Current behavior | Notes |
|---|---|---|---|
| — | — | — | All 11 functional requirements are implemented at least partially. |

---

## B. Partially Implemented

### B1. FR-001 — Supported locations: list only configured cities/areas with known required-data coverage

| Field | Detail |
|---|---|
| **Requirement ID** | FR-001 |
| **Original PRD expectation** | The cities/areas catalogue lists only configured locations, and each location's required-data coverage is known and disclosed. The wording "list **only** ... with known required-data coverage" implies coverage-gating at the list level. |
| **Current behavior** | `GET /api/v1/cities/` (`CityListView`) returns **all** ACTIVE cities with **no coverage filtering and no coverage metadata**. `GET /api/v1/areas/` (`AreaListView`) does annotate each area with `assessment_ready`, `available_indicators`, `missing_indicators`, `readiness_status`, `freshness_status` via `compute_area_readiness`. Frontend `LocationsPage` exposes per-area readiness. |
| **Exact missing functionality** | City-level listing is not restricted to cities with known data coverage, and the `/cities/` response carries no coverage/readiness metadata. The "only ... with known required-data coverage" clause is not enforced at the city level, even though area-level coverage IS exposed. |
| **Relevant source files** | `backend/apps/cities/views.py` (`CityListView`, `AreaListView`); `backend/apps/cities/readiness.py` (`compute_area_readiness`); `backend/apps/cities/serializers.py` (`CitySerializer`, `AreaSerializer`) |
| **Dependencies** | Area readiness computation (`compute_area_readiness`) already exists and can be reused to derive per-city coverage. |
| **Suggested implementation** | Annotate `/cities/` with a coverage/readiness summary (e.g. number of ready areas, whether any area has required-data coverage), and/or filter the city list to cities that have at least one assessment-ready area when the "supported locations with known coverage" semantics are required. |
| **Priority** | Medium |
| **Estimated complexity** | Small |

### B2. UI-001 — Responsive demo performance (layout / performance)

| Field | Detail |
|---|---|
| **Requirement ID** | UI-001 |
| **Original PRD expectation** | The PRD non-functional requirements include "responsive demo performance": the UI should adapt across viewports and the demo should perform acceptably. |
| **Current behavior** | The frontend uses Tailwind-based responsive layout throughout (`sm:`/`md:`/`lg:` prefixes, responsive grid columns, collapsible sidebar hidden on `lg`). **No dedicated performance/load testing, performance budgets, or measured demo-performance targets exist in the repository.** Frontend tests render static markup only and make no viewport or performance assertions. |
| **Exact missing functionality** | Performance/load verification is absent; there is no evidence that demo interactions complete within an acceptable time under load, and no performance acceptance target is defined. |
| **Relevant source files** | `frontend/src/app/AppShell.tsx`; `frontend/src/app/AppPages.tsx`; `frontend/vite.config.ts` |
| **Dependencies** | None (test tooling would need to be added). |
| **Suggested implementation** | Add frontend performance/load tests (e.g. measure navigation/render timing, largest-contentful-paint proxy, or run the E2E browser audit under simulated load) and define a demo performance acceptance target. |
| **Priority** | Low |
| **Estimated complexity** | Medium |

### B3. FR-011 — Report export (stretch): export a simple area summary if time permits

| Field | Detail |
|---|---|
| **Requirement ID** | FR-011 |
| **Original PRD expectation** | Export a **simple area summary** if time permits (P1 stretch). |
| **Current behavior** | `GET /api/v1/assessments/{id}/export/` (`AssessmentExportView`) supports `format=csv` and `format=html`/`pdf`. It exports an **assessment-run report** for one saved assessment (metadata, indicator breakdown/provenance, recommendations, disclaimers), keyed by assessment ID. CSV content and HTML printable report are tested (backend `AssessmentPersistenceTests`/`AssessmentExportView` assertions; E2E Steps 5–6). |
| **Exact missing functionality** | The PRD asks for an **area summary** (area-centric), but the implementation exports an **assessment report** (assessment-run-centric). These are not equivalent: an area summary would summarize area-level readiness/indicators/latest assessment, whereas the implementation exports a single assessment run's detail. |
| **Relevant source files** | `backend/apps/assessments/views.py` (`AssessmentExportView`); `backend/apps/assessments/templates/assessments/export_report.html`; `frontend/src/app/AppPages.tsx` (`AssessmentDetailPage`); `frontend/src/services/api.ts` (`assessmentExportUrl`) |
| **Dependencies** | Assessment export endpoint already exists; only the output framing needs realignment with "area summary" wording, or document the deviation as an accepted stretch variation. |
| **Suggested implementation** | Either re-scope the export to an area-level summary keyed by area, or explicitly document that the assessment-run report is the implemented stretch variation and does not fully satisfy "simple area summary." |
| **Priority** | Low (P1 stretch requirement) |
| **Estimated complexity** | Small |

### B4. UI-002 — Readable contrast and labelled controls

| Field | Detail |
|---|---|
| **Requirement ID** | UI-002 |
| **Original PRD expectation** | Readable contrast **and** labelled controls (PRD non-functional requirements paragraph — a conjunction; both parts required). |
| **Current behavior** | Labelled controls IS evidenced: `FormField`/`FilterSelect` render `<label>`; `Badge` variants convey state; `aria-label` on buttons; `aria-live="polite"` on `LoadingPanel`; `role="alert"` on `ErrorPanel`. Frontend tests render static markup confirming labels/badges. Readable contrast is NOT evidenced: no a11y tooling (e.g. axe-core), no contrast-ratio measurement, no visual/accessibility test. |
| **Exact missing functionality** | Automated contrast-ratio / accessibility verification for key UI controls. |
| **Relevant source files** | `frontend/src/app/AppUI.tsx`; `frontend/src/app/AdminDataManagement.tsx`; `frontend/src/components/ui/*.tsx` |
| **Dependencies** | None (a11y test tooling to be added). |
| **Suggested implementation** | Add an accessibility/contrast check (e.g. axe-core) to CI and/or frontend test suite; verify contrast ratios for key controls pass. |
| **Priority** | Low |
| **Estimated complexity** | Small |

---

## C. Incorrect Implementation

**Finding: None identified.**

No implemented feature was found to behave differently from the PRD in a way that constitutes an incorrect implementation. Notable consistencies:

- **Scoring (FR-004):** The engine implements the documented provisional specification (`weighted-relative-index-v1`, z-normalization, 0.70/0.30 weights, `ROUND_HALF_UP`, out-of-bounds treated as `INVALID` not clipped, 100% minimum coverage → `INSUFFICIENT_DATA`), matching `RISK_SCORING.md`.
- **Risk categories (FR-004 / NFR-002):** `RISK_SCORING.md` §5 states category labels such as Low/Moderate/High/Very High are **not approved**; the implementation uses clearly-provisional labels (`illustrative_low`/`illustrative_moderate`/`illustrative_high`) and returns `category_is_provisional: true`, which is consistent with the PRD's provisional-demo stance rather than incorrect.
- **Illustrative data (FR-008):** Demo/provider data is visibly labelled `data_class: illustrative` and `ILLUSTRATIVE DEMO`, never presented as observed — consistent with the PRD and MVP data policy.
- **Map (FR-003):** The PRD permits "geometry **or** representative markers"; representative markers (OpenStreetMap iframe + radar) are implemented with a `geometry_limitation` disclosure — consistent, not incorrect.

| Requirement ID | Original PRD expectation | Current behavior | Assessment |
|---|---|---|---|
| — | — | — | No incorrect implementation found. |

---

## D. Unverified

**Finding: No requirement is fully unverified, but three lack automated evidence for at least one aspect.**

All 18 requirements have code-level evidence. However, the following specific aspects cannot be confirmed by automated tests in the repository:

| Requirement ID | Aspect not covered by automated tests | Current evidence | Suggested verification |
|---|---|---|---|
| UI-001 | Demo performance / load behavior | Responsive layout present in code; no performance tests | Add performance/load tests and an acceptance target |
| UI-002 | Readable contrast (labelled controls IS evidenced) | Labelled controls evidenced via markup; no contrast-ratio measurement or a11y test | Add automated contrast/a11y verification |
| SEC-001 | Absence of committed secrets | `.env` gitignored, `.env.example` placeholders, config reads from env | Add a pre-commit/CI secret-scan check; no credentials were read during this read-only audit |

No requirement was marked UNVERIFIED in the compliance matrix because each has at least code/config evidence; the aspects above are noted as lacking automated confirmation rather than lacking any evidence.

---

## E. Additional Features (not required by the original PRD)

The PRD (and SRS) state that "Authentication/permissions are not assumed until designed." The implementation goes beyond the PRD in several areas. These are **not** PRD requirements and are listed for transparency only.

| Additional feature | Description | Relevant source files | PRD relation |
|---|---|---|---|
| User authentication & registration | Student registration, login/logout, session auth, CSRF, rate-limited auth endpoints, `Student` group assignment | `backend/apps/authentication/`, `frontend/src/auth/`, `frontend/src/services/api.ts` | Beyond PRD (SRS: auth not assumed until designed) |
| Role-based access control | Student vs staff/superuser; admin data-management endpoints require `is_staff`/`is_superuser`; non-staff users see only their own assessments (404 isolation) | `backend/apps/datasets/views.py` (`IsHeatShieldAdmin`); `backend/apps/assessments/views.py`; `frontend/src/app/AppShell.tsx` | Beyond PRD |
| Protected application routes | `/app/*` routes require authentication; unauthenticated users redirected to login | `frontend/src/App.tsx` (`ProtectedApplication`) | Beyond PRD |
| Assessment idempotency | `Idempotency-Key` header with scoped fingerprinting, replay/conflict semantics | `backend/apps/assessments/views.py`; `backend/apps/assessments/models.py` (`AssessmentIdempotencyRecord`) | Beyond PRD |
| Historical assessment mode | `assessment_mode: historical` with extended age window | `backend/apps/assessments/engine.py` (`_latest_observation_inputs`) | Beyond PRD |
| Admin data management (CRUD) | Data sources, datasets, indicator observations create/update (no delete) with validation | `backend/apps/datasets/views.py` (`AdminDataViewSet`); `frontend/src/app/AdminDataManagement.tsx` | Beyond PRD |
| Data-source approval workflow | `approval_status` on sources; active datasets require an APPROVED source | `backend/apps/datasets/models.py` (`Dataset.clean`) | Beyond PRD (supports data provenance) |
| Cross-user assessment isolation | Non-staff users can read/export only their own runs; staff can read all | `backend/apps/assessments/views.py`; E2E Step 7 verifies | Beyond PRD |
| Weather endpoint with scenarios | `GET /api/v1/weather/` with `standard`/`hot_dry`/`hot_humid`/`moderate`/`heavy_rainfall` scenarios; IMD explicitly unavailable | `backend/apps/datasets/views.py` (`WeatherDataView`); `backend/apps/datasets/providers/demo.py` | Supports FR-004/FR-008 but the scenario framework is beyond the minimal PRD |
| Inventory pagination & filtering | Paginated, searchable, filterable read-only inventory APIs | `backend/apps/datasets/views.py`; `frontend/src/services/api.ts` | Supports FR-01/FR-06 but exceeds minimal PRD |
| Recommendation rule listing | `GET /assessments/recommendation-rules/` | `backend/apps/assessments/views.py` (`RecommendationRuleListView`) | Supports FR-007 |

---

## 2. Summary of gaps requiring work

| Category | Count | Requirement IDs |
|---|---|---|
| Not Implemented | 0 | — |
| Partially Implemented | 4 | FR-001, UI-001, FR-011, UI-002 |
| Incorrect Implementation | 0 | — |
| Unverified (aspect-level) | 2 | UI-001 (performance), SEC-001 (secret-scan) |
| Additional Features (beyond PRD) | 12 | — (listed above, not PRD obligations) |

The only mandatory PRD gaps are **FR-001** (city-level coverage gating), **FR-011** (export is assessment-run report, not a simple area summary), **UI-001** (performance verification), and **UI-002** (readable contrast not evidenced). FR-001 is P0; the others are P1/low-to-medium complexity and do not block the core end-to-end workflow.

---
*End of gap analysis. Read-only audit; no source code, database, environment, backup, or Git history was modified.*
