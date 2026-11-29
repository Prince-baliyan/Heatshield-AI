# Testing strategy index

The existing detailed test plan is maintained in [TEST_STRATEGY.md](./TEST_STRATEGY.md). This file records the real-data project-specific baseline and constraints without duplicating that plan.

## T100 — isolated backend test database

Django test execution was confirmed safe only after overriding `settings.DATABASES`
to `django.db.backends.sqlite3` with `NAME=":memory:"` before `django.setup()`,
then asserting the active engine and name before test discovery. Django's test
runner creates/uses its test schema in that in-memory SQLite database. This
process does not select the configured development MySQL database. Never remove
the override or run database-writing tests against MySQL without a separately
approved, verified test database.

The initial isolated full suite passed: **238 tests, 236 passed, 2 skipped**.
After the Phase 1 eligibility/readiness changes, the full suite passed:
**255 tests, 253 passed, 2 skipped**. The focused weather/readiness selection
passed **167 tests, 165 passed, 2 skipped**.

## Phase 0 baseline

Executed successfully on 2026-11-28:

- Frontend tests: 36 passed.
- TypeScript checks for app and tooling: passed, with no output emitted.
- Vite production build: passed in a unique temporary directory outside the repository.
- Django system check: passed.
- `makemigrations --check --dry-run`: no model changes detected.
- `showmigrations --plan`: all listed migrations applied.

At the time of the Phase 0 baseline, the backend test suite was not run because
its test-database behavior had not yet been isolated. This was subsequently
resolved under T100 above.

## T111 — persistent isolated database and end-to-end verification

The configured Django database in `backend/config/settings.py` is MySQL, with
its connection parameters sourced from environment variables. No environment
secrets were printed or used for this test. A separate disk-backed SQLite
database, `/tmp/heatshield-phase1-production.sqlite3`, was configured before
Django setup and asserted by exact engine/name. The existing MySQL development
database was never selected.

On 2026-11-28 the following was executed against that dedicated file:

1. Applied Django migrations, including the Phase 1 datasets, indicators, and
   assessment migrations.
2. Created isolated Meerut city/point and a test-only source fixture.
3. Injected one historical provider failure and verified a `FAILED` ingestion
   run with its error code was persisted.
4. Retrieved historical data successfully, then repeated the same request.
   The initial repeat test exposed duplicate records because the response hash
   included volatile provider metadata. Dataset identity was changed to hash
   normalized dates and measurements; each run still keeps its raw response
   hash. The retry then created zero additional observations.
5. Retrieved/persisted 72 forecast rows. Past valid times were marked stale,
   yielding `PARTIAL`. An exact duplicate forecast row was rejected by model
   validation/unique constraint; separate retrievals remain distinct forecast
   snapshots by design.
6. Started a fresh Django process against the same SQLite file. It observed 30
   applied migrations, 3 historical observations, 72 forecast rows, 4 ingestion
   runs, and intact source/time provenance.
7. Queried authenticated `/api/v1/data-readiness/` after restart: HTTP 200,
   one area, zero assessment-ready areas, zero assessment-eligible indicators,
   and one recorded failed run.

This verifies disk persistence and the SQLite migration/provider/API path, not
MySQL-specific migration behavior or a production database deployment. The
test fixture's source approval value was not legal approval.

## Phase 1 verification state

- Open-Meteo historical and forecast requests were executed and persisted in
  both asserted in-memory SQLite and the separate disk-backed SQLite file above.
- No migration or write was made to the existing development database.
- `manage.py check` passed with no issues; `makemigrations --check --dry-run`
  reported no model changes. Both commands ran under the asserted in-memory
  SQLite settings.
- Frontend tests passed: **36 tests**. App and tooling TypeScript checks passed
  with no output. Vite production build passed in a unique `/tmp` directory
  without replacing `frontend/dist`.
- The full backend run emitted existing naive-datetime runtime warnings from
  assessment and dataset test fixtures; there were no test failures.
- A geoBoundaries simplified India ADM2 GeoJSON was downloaded to temporary
  storage (outside the repository) and validated with Shapely 2.2.0 installed
  into a temporary target directory. All 735 ADM2 features and 36 ADM1 state
  features were geometrically valid; no dependency was added to the project.
- Exact final frontend/backend checks and `git diff --check` are recorded in
  the current task's final implementation log.

## Requirements for later phases

In addition to the test layers in `TEST_STRATEGY.md`, real-data work must test
provider failure, malformed responses, units, source timestamps, freshness,
duplicate handling, provenance, coverage, permission boundaries, and honest
unavailable states. Scientific validation is separate from software-test
success. Keep provider fixtures synthetic, deterministic, and clearly test-only.

## T117 isolated MySQL evidence

On 2026-11-28 an isolated MySQL 8.0.46 server was initialized at
`127.0.0.1:3307` with datadir `/tmp/heatshield-mysql-isolated/` and database
`heatshield_phase1_test`. Django migrations were applied only there.

Verified:

- Server version/configuration and utf8mb4 character set.
- Historical, forecast, deduplication, provider-failure, and recovery test paths.
- 186 focused Django tests across provider/import/readiness/cities/indicators/assessments:
  **186 passed**.
- Fresh Django process restart: 2 observations, 1 forecast, 3 ingestion runs,
  1 dataset, 1 area, and 0 assessment-eligible datasets persisted.
- InnoDB engine, primary/foreign-key/unique/check constraints, and relationship
  fields on the isolated database.
- Readiness remained not-ready and no assessment was created from isolated or
  synthetic records.

No existing development database was connected or modified. The test database
result is evidence of isolated MySQL compatibility, not production credentials,
scientific validity, or a live commercial provider entitlement.
