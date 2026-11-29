# PRD Test Coverage — HeatShield-AI

## 1. Audit purpose, scope and method

This document is Part 6 of a read-only PRD compliance audit. It inventories the existing automated tests and maps them to the PRD requirements, then identifies which requirements have automated verification, only manual verification, or no verification.

**No tests were executed.** Per the audit rules, no database-writing test was run, no migration was applied, and no development/E2E database was modified. Tests that use Django `TestCase` touch the database (wrapped in rollback transactions) and would require a configured MySQL database and explicit permission to run safely; they were inspected statically only.

**Authoritative PRD:** `/home/prince-balyan/Projects/HeatShield-AI/docs/PRD.md`.

**Requirement inventory (18):** FR-001…FR-011, NFR-001…NFR-004, UI-001…UI-002, SEC-001.

## 2. Test inventory

### Backend tests (Django)

| Test file | Test classes | Approx. test methods | Database use |
|---|---|---|---|
| `backend/apps/assessments/tests.py` | `AssessmentModelTests`, `AssessmentEngineTests`, `RecommendationEvaluatorTests`, `AssessmentAPIValidationTests`, `AssessmentPersistenceTests` | 93 | `TestCase` (DB-backed, rolled back) + `SimpleTestCase` (no DB) |
| `backend/apps/cities/tests.py` | (incl. `AreaReadinessTests`, comparison/ranking tests) | 43 | `TestCase` |
| `backend/apps/datasets/tests.py` | `DatasetModelTests`, `WeatherDataAPITests`, `InventoryReadOnlyAPITests`, `AdminDataManagementAPITests`, `EmptyInventoryAPITests`, `OpenMeteoIngestionTests`, `InventoryQueryValidationAPITests` | 42 | `TestCase` |
| `backend/apps/authentication/tests.py` | — | 15 | `TestCase` |
| `backend/apps/indicators/tests.py` | — | 16 | `TestCase` / `SimpleTestCase` |
| `backend/apps/common/tests.py` | — | 4 | `TestCase` |

**Total backend test methods: ~213.**

### Frontend tests (Node `node:test` + React server rendering)

| Test file | Tests | Approach |
|---|---|---|
| `frontend/tests/component_states.test.tsx` | 5 | `renderToStaticMarkup` (static HTML assertions): `LoadingPanel`, `ErrorPanel`, `EmptyState`, `AssessmentAnalytics` (INSUFFICIENT_DATA, illustrative labelling), `assessmentExportUrl` |
| `frontend/tests/interactive_behavior.test.tsx` | 5 | `renderToStaticMarkup` + mocked `globalThis.fetch`: `formatAreaType`/`LocationMapMarker`, datetime conversion, `DEMO_SCENARIOS`/`ProviderPreview`, `validateAssessmentForm`/`buildAssessmentPayload`, API client (`createAssessment`, `getWeather`, `saveAdminDataset`, network/error parsing) |

**Total frontend tests: 10.** These render statically or mock the network; none drive a live browser or live backend.

### Browser E2E tests

| Test file | Approach |
|---|---|
| `tests/e2e/run_browser_test.js` | Chrome DevTools Protocol (CDP) over native WebSocket; full user journey: login → locations → create assessment → detail → CSV export → HTML export → cross-user isolation (logout/login as second user, expects 404) |
| `tests/e2e/run_extended_browser_test.js` | Extended browser audit (inspected statically; not executed) |
| `tests/e2e/part6_fixtures.py` | Fixture/helper module for E2E |

**E2E note:** The E2E suite creates users and assessment runs (mutates the database) and requires a running backend + frontend + Chrome. It was **not executed** per the read-only audit rules.

## 3. Requirement-to-test coverage matrix

| Requirement ID | PRD requirement | Automated tests? | Test type / evidence | Verifies actual behavior? | Coverage assessment |
|---|---|---|---|---|---|
| FR-001 | Supported locations: list only configured cities/areas with known required-data coverage. | Partial | `backend/apps/cities/tests.py` — `AreaReadinessTests`, inventory list tests | Yes (areas + readiness) | Areas/readiness tested; **city-level coverage-gating itself is not tested** (consistent with the FR-001 gap — the filter doesn't exist, so there is nothing to test) |
| FR-002 | Area selection: allow selection of a supported area. | Indirect | Backend cities list/area tests; E2E Step 3 (select area → create assessment) | Yes (E2E) | Backend area listing tested; frontend selection flow covered by E2E only |
| FR-003 | Map: display configured area geometry or representative markers. | Yes | `frontend/tests/interactive_behavior.test.tsx` — `LocationMapMarker` null/undefined/ward/city; E2E Step 2 (map marker + iframe) | Partial | Component rendering tested (static markup); no live-map assertion |
| FR-004 | Assessment: calculate score/category using the documented scoring specification. | Yes | `backend/apps/assessments/tests.py` — `AssessmentEngineTests` (deterministic score; missing → INSUFFICIENT_DATA; out-of-bounds not clipped; wrong unit excluded; illustrative LOW_CONFIDENCE labelled/scored; no usable inputs → unavailable; configuration fingerprint/registry; invalid bounds/weights/direction rejected) | **Yes** — strong unit coverage of actual scoring arithmetic | Strong |
| FR-005 | Explanation: display contributing indicators and their influence/direction. | Yes | Backend indicator serializer/model tests; `frontend/tests/component_states.test.tsx` — `AssessmentAnalytics` renders indicators/source/period | Yes | Indicator explanation fields tested |
| FR-006 | Data quality: expose missingness, source and freshness/coverage notes where available. | Yes | `backend/apps/cities/tests.py` — `AreaReadinessTests` (missing indicators, freshness status, observation age, period alignment) | Yes | Readiness/data-quality diagnostics tested |
| FR-007 | Recommendations: show response suggestions mapped to assessment drivers. | Yes | `backend/apps/assessments/tests.py` — `RecommendationEvaluatorTests` (matching/non-matching, indicator conditions, invalid operator/field rejected) | **Yes** — rule-matching logic tested | Strong |
| FR-008 | Sample data: visibly label sample/illustrative data. | Yes | `backend/apps/datasets/tests.py` — demo provider labelled/timestamped tests; `frontend/tests/component_states.test.tsx` — illustrative labelling in `AssessmentAnalytics` | Yes | Illustrative labelling tested |
| FR-009 | Errors: show useful messages when location/data/assessment is unavailable. | Yes | `backend/apps/assessments/tests.py` — `AssessmentAPIValidationTests` (invalid source, auth required); `backend/apps/datasets/tests.py` — 401 anonymous / 403 student / 400 validation; E2E Step 7 (cross-user 404) | **Yes** — error statuses and cross-user isolation tested | Strong |
| FR-010 | Comparison (stretch): compare areas if time and data permit. | Yes | `backend/apps/cities/tests.py` — comparison/ranking tests | Yes | Comparison/ranking tested |
| FR-011 | Report export (stretch): export a simple area summary if time permits. | Yes | `backend/apps/assessments/tests.py` — CSV and HTML export content assertions; `frontend/tests/component_states.test.tsx` — `assessmentExportUrl`; E2E Steps 5–6 (fetch CSV + HTML in browser) | **Yes** — export mechanism + content + browser fetch verified | Strong for the export mechanism; note the export is assessment-run-centric, whereas the PRD asks for a "simple area summary" (see compliance matrix FR-011 = PARTIAL) |
| NFR-001 | Usability. | Indirect | E2E full journey (`run_browser_test.js`) | Yes (E2E) | End-to-end usability flow exercised by E2E only |
| NFR-002 | Explainability. | Yes | `backend/apps/assessments/tests.py` — configuration fingerprint/snapshot immutability | Yes | Configuration versioning/snapshot immutability tested |
| NFR-003 | Reliability for invalid/incomplete inputs. | Yes | `backend/apps/assessments/tests.py` — `AssessmentEngineTests` (INSUFFICIENT_DATA, out-of-bounds not clipped); `backend/apps/datasets/tests.py` — missing distinct from zero | Yes | Failure/insufficient-data behavior tested |
| NFR-004 | Maintainable scoring logic with tests. | Yes | `backend/apps/assessments/tests.py` — `AssessmentEngineTests` | Yes | Scoring logic has dedicated unit tests |
| UI-001 | Responsive demo performance (layout/performance). | **No** | None | **No** | No performance/load tests or viewport tests exist |
| UI-002 | Readable contrast and labelled controls. | Partial | `frontend/tests/*` — static markup renders labels/badges | No (static only) | Markup presence tested; contrast ratios not programmatically verified |
| SEC-001 | Secrets outside source control. | **No** | None (configuration inspection only) | **No** | No automated secret-scan / env-absence test |

## 4. Coverage summary

| Coverage category | Count | Requirement IDs |
|---|---|---|
| Automated tests verify actual behavior | 11 | FR-003(partial), FR-004, FR-005, FR-006, FR-007, FR-008, FR-009, FR-010, FR-011, NFR-002, NFR-003, NFR-004 |
| Only static rendering / mocked API | 2 | UI-002, (FR-003 map rendering is static-markup only) |
| E2E (live browser, not executed) | 1 journey | NFR-001, FR-002, FR-003, FR-009, FR-011 (journey-level) |
| Manual verification / config inspection only | 3 | FR-001(city gating), UI-001, SEC-001 |
| No verification | 1 (aspect) | UI-001 performance |

**Note:** Counts overlap because a requirement can be covered by more than one test type. Strictly, every one of the 18 requirements has at least code/config evidence; the gaps are in *automated* verification of FR-001 city coverage-gating, UI-001 performance, and SEC-001 secret-scanning.

## 5. What the tests do and do not cover

### Covered with actual-behavior assertions (strong)
- **Assessment calculation:** deterministic score, INSUFFICIENT_DATA on missing/insufficient data, out-of-bounds treated as INVALID (not clipped), wrong unit excluded, LOW_CONFIDENCE illustrative labelled and scored, period-mismatch → no score, stale/future/incomplete periods excluded, inactive datasets and unapproved sources excluded, duplicate observation rejected by API and DB constraint, invalid query parameters → 400.
- **Permissions / cross-user access:** anonymous → 401 on inventory and assessment writes; student → 403 on admin endpoints; non-staff users see only their own assessments; E2E verifies user 2 cannot read/export user 1's run (expects 404).
- **Exports:** CSV content (assessment metadata, indicator breakdown, recommendations, disclaimers, formula neutralization) and HTML printable report; E2E fetches both in browser.
- **Failure / insufficient-data cases:** missing indicator, out-of-bounds temperature/humidity, mismatched periods, stale observations, no usable observations → `INSUFFICIENT_DATA` with null score retained as `201`.

### Static rendering or mocked API only (behavior not proven against a live backend)
- Frontend `component_states.test.tsx` and `interactive_behavior.test.tsx` use `renderToStaticMarkup` and a mocked `globalThis.fetch`. They confirm markup, labels, validation functions, URL building, and error parsing — but not integration with a running Django server.

### Not covered by automated tests
- **UI-001 demo performance/load:** no performance budget, no load test, no viewport/responsive assertion.
- **SEC-001 secret absence:** no CI secret scan or test asserting `.env`/secrets are excluded from source control.
- **FR-001 city-level coverage gating:** the gating behavior doesn't exist yet (it is the gap itself), so there is no test for it.

## 6. Running the tests safely (read-only guidance)

**Do not execute these without explicit permission and a configured database.**

- **`SimpleTestCase` tests** (e.g. many in `assessments/tests.py` `AssessmentEngineTests`, `RecommendationEvaluatorTests`, `AssessmentAPIValidationTests`; `DatasetModelTests`) do not touch the database and are safe to run in isolation against the code.
- **`TestCase` tests** (most of `cities`, `datasets`, `authentication`, `indicators`, `common`, and `AssessmentPersistenceTests`) hit the configured MySQL database. Each test runs in a transaction that is rolled back, but they still require `DATABASE_*` settings to be valid and a running MySQL instance (default `127.0.0.1:3306`, database `heatshield_ai`, per `backend/config/settings.py` and `backend/.env.example`). Running them would not persist data, but it requires a live database connection.
- **E2E browser tests** (`tests/e2e/run_browser_test.js`) mutate the database (create `audituser1`/`audituser2` and assessment runs) and require a running backend (Django on port 8000), frontend (Vite on port 5173), and Chrome with remote debugging on port 9222. They require `FRONTEND_URL`, `CDP_URL`, `AUDIT_PASSWORD` env vars. **These must not be executed during this audit.**

To run backend tests safely you would need: a MySQL 8.0 instance, the `DATABASE_*` env vars configured (not committed), migrations applied to a throwaway/test database, and `pytest`/`manage.py test` invoked against that test database. No such execution was performed here.

## 7. Testing / verification completion (basis for Part 7)

Of the 18 PRD requirements:
- **Automated behavior verification:** strong for the scoring engine, recommendations, errors/auth, exports, readiness/data quality, and comparison (FR-004…FR-011 plus NFR-002…NFR-004).
- **E2E journey verification:** one comprehensive browser audit exists but was not executed; it covers the core acceptance-criteria flow (login → locations → create → detail → export → cross-user isolation).
- **Not automated:** UI-001 (performance), SEC-001 (secret scan), and FR-001 city-level coverage-gating.

Testing/verification completion is therefore high for core logic but incomplete for performance, security-scanning, and the FR-001 city-gating behavior.

---
*End of test coverage document. Read-only audit; no tests were executed and no database was modified.*
