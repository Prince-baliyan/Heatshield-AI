# Data architecture — current state and proposed foundation

**Status:** Phase 1 implementation record; geographic boundary and scoring-method decisions remain blocked.

## Current architecture

The backend is Django/DRF with MySQL and route families mounted under `/api/v1/`. Current concepts include cities and areas, dataset sources and datasets, indicator observations, assessment runs, assessment-indicator snapshots, and recommendation records. The audited route declarations are in `backend/config/urls.py`, `backend/apps/cities/urls.py`, and `backend/apps/assessments/urls.py`.

An `Area` can hold representative latitude/longitude coordinates. The current schema does not evidence an administrative district registry with polygon geometry, raster grids, or a spatial aggregation service. A city-level point is not a district boundary.

Indicator observations reference their area, dataset, indicator, date period, unit, and quality fields. Phase 1 adds a nullable source-record key and retrieval timestamp. Assessment-indicator snapshots now retain a nullable foreign key to the source observation, while the copied input value remains in the snapshot so older results are not overwritten or lost when a source observation is removed.

Phase 1 adds an Open-Meteo adapter for historical daily and forecast hourly data, a separate `WeatherForecast` model, and a `DataIngestionRun` ledger. The historical and forecast management commands are manual; no scheduler, raster-processing path, district geometry model, or spatial database extension is present. New Open-Meteo historical datasets start `assessment_eligible=False`: daily means align with current date/unit columns, but the assessment method's measurement semantics have not been approved. Forecasts are never stored as assessment observations.

## Data flow currently evidenced

```text
Manual Open-Meteo archive request
  -> bounded request, schema/unit/date/value validation
  -> DataIngestionRun + Dataset + IndicatorObservation (manual import command)
  -> stored as derived data; scoring eligibility is disabled pending method review

Manual Open-Meteo forecast request
  -> bounded request, schema/unit/valid-time validation
  -> DataIngestionRun + separate WeatherForecast rows
  -> past-valid-time values are marked STALE; forecasts are not assessment inputs

Eligible stored observations
  -> assessment method/freshness checks
  -> AssessmentIndicator snapshot + nullable source-observation FK
  -> readiness API and dashboard

Synthetic demo provider
  -> explicitly illustrative provider payload
  -> demo assessment preview / assessment flow
  -> labelled illustrative assessment snapshot
```

The Phase 0 development runtime snapshot had missing required temperature/humidity. Phase 1 import verification ran only against a separate persistent SQLite file, never against the development MySQL. After process restart, the readiness API reported provider observations and forecasts persisted but zero assessment-eligible indicators and zero ready areas.

## Implemented Phase 1 constraints

The implementation reuses existing source, dataset, area, observation, and assessment models. Additive migrations were applied on both in-memory test SQLite and a separate persistent SQLite file at `/tmp/heatshield-phase1-production.sqlite3`; neither the development MySQL database nor its migration state was changed. The repeated live historical import initially exposed response-metadata-driven duplicate datasets. Dataset identity now fingerprints normalized dates/values while each `DataIngestionRun` retains its distinct raw response hash; repeat import of unchanged measurements creates no duplicate observations. Implemented behavior:

1. **Observations:** retain source/dataset, source record/date key, area, indicator, value/unit, date period, retrieval time, quality, and transformation notes. Exact upstream model version is recorded as unknown when absent from the response.
2. **Forecasts:** persist provider, retrieval time, valid time, area/grid, variable/value/unit, quality, provenance, and ingestion-run link in a dedicated model.
3. **Ingestion runs:** retain source/area/dataset, operation, status, timestamps, request URL, response hash, record counters, safe diagnostics, and error code.
4. **Assessment reproducibility:** preserve immutable value snapshots and link each eligible stored-observation input to its source observation. `SET_NULL` preserves historical snapshots if a source record is later removed.
5. **Assessment compatibility:** add a per-dataset `assessment_eligible` gate. The importer sets it false for Open-Meteo daily means pending a method-level review; forecasts remain separate.
6. **Missing and invalid data:** no synthetic fallback is used by ingestion. Null/sentinel values remain missing, malformed values fail the run, and forecast times earlier than retrieval are stored as stale.

No model names, weights, geometry storage backend, or migration strategy are approved by this audit.

## Remaining design decisions

- Select geography and storage only after an acceptable boundary source is verified. **Blocked:** geoBoundaries India ADM2 was downloaded and inspected as a candidate (2021 ADM2; 735 simplified features vs 736 metadata; 75 UP spatial matches; CRS84; no invalid inspected geometries). It is not accepted for app use pending current official source/vintage verification, stale district labels, and ODbL legal review.
- Evaluate GeoDjango/PostGIS versus a documented alternative against hosting, query, scale, and operational constraints.
- Preserve source CRS and record transformations; validate geometry before it can affect output.
- Decide natural keys/idempotency and retention for imported observations, forecast revisions, and raw response evidence.
- Distinguish point observations, model grid values, raster pixels, area aggregates, and forecasts in types and API contracts.
- Keep unavailable/partial coverage explicit; do not impute values silently.
- Preserve all existing API endpoints and authentication/ownership behavior.

## Remaining architecture decisions

The source-to-output lineage and tests for missing/stale/invalid inputs are implemented. Still pending are purchase/configuration of a production-licensed weather tier, methodology approval for daily-mean scoring compatibility, acceptance of a current/authorized district boundary source, a scheduled-refresh/retention policy, and any raster/geospatial architecture. Live provider persistence and the readiness API were verified across fresh application processes on persistent SQLite; MySQL-specific production behavior and the development database remain untouched.

## 2026-11-28 MySQL verification and blocker record

An isolated MySQL 8.0.46 instance was initialized under `/tmp/heatshield-mysql-isolated/` on 127.0.0.1:3307 with an isolated `heatshield_phase1_test` database. The server configuration used utf8mb4/utf8mb4_unicode_ci and InnoDB tables. Django migrations were applied only to that database. A clean 186-test provider/import/readiness/assessment/cities/indicator selection passed under MySQL after a hardcoded primary-key test assertion was replaced with a dynamic primary-key assertion.

The isolated main database was also verified across fresh Django processes: 2 observations, 1 forecast, 3 ingestion runs, 1 dataset, 1 area, and 0 assessment-eligible datasets persisted; the browser readiness/API reported a not-ready area and no eligible indicators. InnoDB primary, foreign-key, unique, and check constraints were present. Historical and forecast rows remained separate and linked to their ingestion/area/source records. This evidence verifies isolated MySQL compatibility only; it does not alter or claim compatibility with the existing development database.
