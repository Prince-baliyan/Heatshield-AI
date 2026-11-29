# TASK-07 — Local Runtime and Authentication Failure Diagnosis

**Date:** 2026-11-27
**Repository:** `/home/prince-balyan/Projects/HeatShield-AI`
**Scope:** Diagnose local service connectivity and current auth/API behavior; do not change application behavior or database records.

## 1. Summary and verdict

**PARTIALLY FIXED**

The known `ERR_CONNECTION_REFUSED` cause was confirmed: at the start of this task neither Vite (`127.0.0.1:5173`) nor Django (`127.0.0.1:8000`) had a listening process. Starting them with the existing project commands restored the frontend and backend. `/login`, health, CSRF, and public city/area endpoints now respond.

The earlier two HTTP 500 failures cannot be conclusively diagnosed: the previous browser snapshot did not include failing request URLs, response bodies, or backend traceback, and no corresponding server logs were available. After starting both services, no HTTP 500 was reproduced. The current login page has unauthenticated `/auth/me/` requests returning 401, and protected assessment reads return 401; these are expected without a session and are not HTTP 500s.

Authentication and protected-page workflow verification remain blocked. The owner declined manual sign-in and supplied no test credentials. No account was guessed or created, and no auth control was bypassed.

## 2. Root cause of connection refusal

Before starting services:

- `ss -ltnp` showed no listeners on ports 5173 or 8000.
- Process-name inspection showed no Vite/Node or Python/Django server process.
- The previously shared browser tab had `chrome-error://chromewebdata/`.
- The prior tool event for reloading `http://127.0.0.1:5173/login` was `net::ERR_CONNECTION_REFUSED`.

This identifies the cause: the local development services were not running. It was not a Vite proxy setting or an API base URL mismatch.

The existing Vite config binds `127.0.0.1:5173`, uses `strictPort: true`, and proxies `/api/v1` to `http://127.0.0.1:8000` by default. Frontend API calls use `/api/v1` by default, so browser traffic is same-origin through Vite's proxy.

Both services were started with existing project commands:

- `cd backend && ./.venv/bin/python manage.py runserver 127.0.0.1:8000 --noreload`
- `npm --prefix frontend run dev -- --host 127.0.0.1 --strictPort`

They reported ready and listened on the expected loopback ports. No service that pre-existed the task was stopped or restarted.

## 3. Root cause of prior HTTP 500 failures

**Historical cause not conclusively identified.**

The prior browser snapshot said two resources returned HTTP 500, but available evidence does not preserve their URLs or response bodies. The old server processes and their tracebacks were not available when this task began. It would be speculation to claim that they were caused by database connectivity, CSRF, or any particular API endpoint.

With the services running, the following direct requests were observed:

| Endpoint | Result | Interpretation |
|---|---:|---|
| `/api/v1/health/` | 200 | Django `HealthView` executes `SELECT 1`; database status was `ok`. |
| `/api/v1/auth/csrf/` | 200 | CSRF bootstrap works. |
| `/api/v1/auth/me/` | 401 | Expected with no authenticated session. |
| `/api/v1/assessments/` | 401 | Expected protected API behavior without a session. |
| `/api/v1/cities/` | 200 | Public city catalogue responds. |
| `/api/v1/areas/` | 200 | Public diagnostic area catalogue responds. |
| `GET /login` via Vite | 200 | Frontend HTML and client app load. |

The current browser login route generated two `/api/v1/auth/me/` requests, both 401. The app maps a 401 from current-user lookup to the signed-out state. The browser console also showed 401s from explicit protected checks. No 500 was observed during current probes.

Therefore the earlier 500 condition is **not reproduced**, but cannot be marked fixed at an endpoint-specific level without the original request evidence. Current service startup and API health are not proof that the historical 500 endpoint is now resolved.

## 4. Configuration and service findings

Inspected:

- `frontend/vite.config.ts`
- `frontend/src/services/api.ts`
- `backend/config/settings.py`
- `backend/config/urls.py`
- `backend/apps/common/views.py`
- `backend/apps/authentication/views.py` and `urls.py`
- `frontend/src/auth/AuthContext.tsx`
- `docs/BACKEND_SETUP.md`
- `docs/COLLEGE_DEMO_TROUBLESHOOTING.md`

Relevant behavior:

- Vite API proxy target defaults to `http://127.0.0.1:8000`; no proxy-target override was exposed by the inspected config.
- Frontend API base defaults to `/api/v1`, matching the Vite proxy prefix.
- Django has session and CSRF middleware enabled. CSRF bootstrap returns a token and a `csrftoken` cookie; only the cookie name/attributes were recorded, never its value.
- Current local CSRF response cookie was `SameSite=Lax`; it did not include `Secure` under this local HTTP development setup. This does not establish session-cookie behavior because no login occurred.
- `/auth/me/` and protected assessment APIs require a valid authenticated session and remained blocked with 401.
- Django health returned `database: ok`. The health view executes `SELECT 1`, so the configured database accepted a connection and query. The database engine in source configuration is MySQL; this is a basic live connection/query check only, not a MySQL migration, locking, or data-integrity verification.
- No `.env` file contents were read or printed. `backend/.env.save` was not opened. No secret values were included in output.

## 5. Authentication verification

The login page loaded at `http://127.0.0.1:5173/login` and rendered labelled username/password fields and a sign-in button.

CSRF bootstrap returned HTTP 200 and a non-empty token field; token and cookie values were not exposed. The frontend client sends `credentials: "include"` for API calls, and its login flow obtains a CSRF token before POSTing credentials.

Unauthenticated checks:

- `/api/v1/auth/me/`: 401.
- `/api/v1/assessments/`: 401.
- `/api/v1/cities/`: 200.

The user explicitly chose not to sign in during this task. No password was requested or handled, no account was created, and no login attempt was made.

**Not verified:** successful login, browser session-cookie persistence, authenticated `/auth/me/` 200, logout, protected endpoint access after login, and student/admin authorization in a live browser.

## 6. Protected-page and main-workflow results

All remain unverified because authentication was unavailable:

- Dashboard data loading.
- Locations, coverage, or map readiness.
- New assessment creation.
- Assessment result.
- Assessment history.
- Assessment CSV/HTML export.
- Area summary CSV/HTML export.
- Authenticated navigation.

No application records were created or modified.

## 7. Responsive results

Only the public login page could be measured; these results are not evidence for the protected pages or TASK-02 acceptance criteria.

| Viewport | `window.innerWidth` | `documentElement.scrollWidth` | `body.scrollWidth` | Horizontal overflow |
|---|---:|---:|---:|---|
| 1440 × 900 | 1440 | 1425 | 1425 | No |
| 1280 × 800 | 1280 | 1265 | 1265 | No |
| 768 × 1024 | 768 | 753 | 753 | No |
| 390 × 844 | 390 | 375 | 375 | No |

The 15px difference is consistent across measured windows and does not indicate horizontal overflow (`scrollWidth` is below `innerWidth`). No protected dashboard, table, navigation sidebar, assessment chart, or result layout was measured. Do not mark UI-001 PASS based on this login-page-only result.

## 8. Network and console errors

- Initial browser tab: connection refused because no service was listening.
- After startup: login page and Vite frontend loaded.
- Current browser console: unauthenticated `/api/v1/auth/me/` 401 responses; explicit unauthenticated protected assessment read returned 401.
- Current direct public API probes and health/CSRF probes returned 200.
- No HTTP 500 reproduced after startup.
- The previous two HTTP 500 request paths and their tracebacks are unavailable; they remain unattributed.

The current 401s are access-control responses and not evidence of an authentication regression. No browser errors for authenticated pages could be collected because login did not occur.

## 9. Tests and verification

Commands/checks executed:

| Command/check | Result |
|---|---|
| `git status --short` | Captured broad pre-existing modified/untracked worktree. |
| `git diff --stat` | 46 tracked files changed before this report; 3,598 insertions, 1,589 deletions. |
| Port/process inspection (`ss -ltnp`, process names only) | No listeners/processes for ports 5173/8000 before startup; both listeners confirmed afterward. |
| `curl` for frontend `/login` | HTTP 200 after startup. |
| `curl` for `/api/v1/health/`, `/auth/csrf/`, `/auth/me/`, `/assessments/`, `/cities/`, `/areas/` | 200, 200, 401, 401, 200, 200 respectively. |
| Browser login-page load | Login page rendered; current-user check returned 401 as expected while signed out. |
| Browser responsive measurements at the four listed viewports | Login page only; no document-level horizontal overflow measured. |
| Focused backend test invocation: `apps.authentication`, `apps.cities.tests.AreaSummaryExportAPITests`, and `apps.assessments.tests.AssessmentExportAPITests`, with configured database overridden in-process to SQLite `:memory:` before Django setup | 31 tests passed; Django system check clean. No configured project DB writes. |
| `npm --prefix frontend test` | 29 passed, 0 failed, 0 skipped. |
| `npm --prefix frontend run typecheck` | Passed. |
| `npm --prefix frontend run build` | Passed. |
| `git diff --check` | Passed after report creation. |

Tests were run on SQLite only and are not MySQL verification. A separate recent audit had run the full backend suite (238 tests: 236 passed, 2 concurrency tests skipped); it was not rerun here. No migrations or application-data writes were performed.

## 10. Files inspected and changed

**Inspected:** the Vite config, API service, Django settings/URLs/health view, auth views/routes/context, backend setup and demo troubleshooting docs, plus current port/process and HTTP status information.

**Changed:** `docs/TASK_07_RUNTIME_DIAGNOSIS.md` only. No application source, tests, package configuration, environment files, or PRD compliance status were changed.

**Final `git status --short`:** The pre-existing 46 modified/deleted tracked paths and pre-existing untracked paths from the initial status remain. The only status addition from this task is `?? docs/TASK_07_RUNTIME_DIAGNOSIS.md`. `git diff --check` and the untracked report whitespace check passed. Nothing was staged, committed, pushed, removed, or restored.

## 11. Remaining blockers and next action

1. The earlier HTTP 500s are not attributable from current evidence. If they recur, capture the failing request URL/status and matching Django traceback with secret values redacted.
2. Authentication cannot be verified without owner-controlled sign-in. The user declined manual sign-in; protected-page checks are blocked.
3. Dashboard/workflow and protected viewport checks remain blocked pending authentication.
4. The local DB answered `SELECT 1`, but MySQL migrations, concurrency behavior, and production database configuration remain unverified.

The development services started for this task are responding on loopback. Do not infer successful authentication or protected-workflow verification from these health checks.

## Final verdict

# PARTIALLY FIXED
