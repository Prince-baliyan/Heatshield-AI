# Real-data strategy and Phase 0 inventory

**Status:** Phase 1 blocker-resolution record; real-data readiness remains incomplete.

**Evidence date:** 2026-11-28.

**Runtime evidence:** Phase 0 read-only catalog snapshot and Phase 1 isolated provider/database checks on 2026-11-28.

**P0 workflow safety update:** The development MySQL database was inspected
read-only and a gzip backup was created before implementation; restore testing
against the development server was blocked by missing temporary-database
creation privileges. No development database migration or application-data write
occurred. Production environments now reject both the synthetic demo provider
and the non-commercial Open-Meteo free endpoint. Demo assessments explicitly
request the demo provider instead of inheriting the configured live provider.
A live Open-Meteo forecast request succeeded without persistence and returned
derived forecast observations for the Meerut coordinates.

## Phase 1 implementation evidence

The Open-Meteo historical and forecast adapters make server-side requests, validate provider responses, and persist records through separate historical-observation and forecast workflows. `DataIngestionRun` retains run outcomes and validation diagnostics. Live retrieval/persistence was verified in a dedicated disk-backed SQLite database at `/tmp/heatshield-phase1-production.sqlite3`. Migrations and ingestion completed in one Django process; a fresh Django process then verified records, provenance, migration state, and the readiness API. The configured development MySQL was not selected or changed.

- Historical values are provider-computed daily means for 2 m temperature and relative humidity (optional wind where returned), not direct station measurements. The response does not identify a fixed underlying model/version.
- New Open-Meteo historical datasets are assessment-ineligible pending review of daily-mean compatibility with the assessment method. Forecast values use a separate model and are never inserted as historical assessment observations; past valid times are marked stale.
- An authenticated data-readiness endpoint and dashboard integration report actual eligible observations, coverage, freshness, ingestion failures, and missing indicators. Illustrative datasets are excluded from real-data readiness.
- The isolated persistent database stored 3 historical indicator observations and 72 hourly forecast rows. The readiness API returned one area, zero assessment-ready areas, zero assessment-eligible indicators, and one recorded injected failure; a subsequent real provider import succeeded. The isolated fixture's source `APPROVED` flag was not a legal or production approval.
- The Phase 0 runtime snapshot found one Meerut City representative point (`28.996330, 77.706192`) with missing required indicators. This is not district coverage; the development database was not modified.
- A geoBoundaries India ADM2 candidate was downloaded and inspected in temporary storage. The simplified collection has 735 valid geometries (API metadata says 736) and 75 Uttar Pradesh representative-point matches, but vintage, source-authority, district-label, and ODbL questions block acceptance. No district data was integrated.

Do not treat this city point as a district boundary or as evidence of district-wide coverage.

## Demo, mock, fixture, and fallback inventory

| Source / location | Role and reachability | Data meaning / safe disposition |
|---|---|---|
| `backend/apps/datasets/providers/demo.py` — `DEMO_SCENARIOS`, `DemoWeatherProvider.fetch_weather` | Synthetic provider reachable through the assessment demo path and weather preview. | Values are generated examples, explicitly labelled `illustrative` / `ILLUSTRATIVE_NOT_OBSERVED`. Keep only as an opt-in, unmistakably labelled demo; never promote to observations. |
| `backend/apps/datasets/providers/factory.py` — `get_weather_provider` | Provides the explicitly synthetic demo provider; unsupported `imd` selection raises an error. | Assessment creation now defaults to stored-observation mode. Demo remains selectable explicitly and is labelled `illustrative`; the public weather-preview route still returns a clearly synthetic response. |
| `backend/apps/datasets/views.py` — weather endpoint; `backend/apps/assessments/engine.py` — demo-provider call in assessment flow | Backend preview/assessment workflow path. | User-triggered illustrative inputs can be saved as illustrative assessment snapshots. Keep the data class and provenance visible. |
| `frontend/src/app/AssessmentCreatePage.tsx` — `DEMO_SCENARIOS`, source state, preview, and submit | User-facing assessment flow defaults to stored observations; demo must be explicitly selected and is limited to a city-level Meerut area. | The UI identifies illustrative scenarios. Demo remains available for controlled demonstrations, never as the default real-data workflow. |
| `frontend/src/app/AssessmentAnalytics.tsx` — illustrative labels and provider-only rainfall display | User-facing assessment result rendering. | Values are read from the saved assessment/provider payload and labelled synthetic; rainfall is not scored. Preserve honest labels and do not infer missing values. |
| `backend/apps/datasets/providers/open_meteo.py`, `backend/apps/datasets/services/open_meteo_import.py`, and `backend/apps/datasets/management/commands/import_open_meteo.py` | Manual historical ingestion path; daily mean temperature/humidity and optional wind. | Model/reanalysis-derived, not a direct station observation. Free API is non-commercial only; daily means are not assessment eligible pending method review. Dataset identity uses a normalized measurement fingerprint; per-run raw response hashes remain in the ingestion log. |
| `backend/apps/datasets/services/open_meteo_forecast.py` and `backend/apps/datasets/management/commands/import_open_meteo_forecast.py` | Manual hourly forecast ingestion into a separate forecast model. | Forecast values retain retrieval/valid times and quality; stale valid times are not treated as current forecasts or assessment inputs. No scheduler is configured. |
| `backend/apps/datasets/models.py` — `DataIngestionRun`, `WeatherForecast`; `backend/apps/indicators/models.py` — observation provenance | Ingestion outcome, separate forecast persistence, and observation source/time provenance. | Migrations were applied and exercised on a dedicated persistent SQLite file. None was applied to development MySQL. |
| `backend/apps/datasets/views.py` and `frontend/src/app/AppPages.tsx` | Authenticated data-readiness API and dashboard UI. | Real persisted-data status with loading/error/partial states; no synthetic measurements are used as fallback. |
| `backend/apps/cities/management/commands/setup_demo_city.py` | Explicit management command creates/reuses a Meerut city and city-level area; defaults coordinates to null. | Setup/demo catalog scaffolding, not an environmental observation or district boundary. Do not run as part of this audit. |
| `backend/apps/assessments/management/commands/setup_recommendation_rules.py` | Development/setup records for rule-based recommendations. | Rules are configuration, not measured environmental data or generated alerts. Review content before operational use. |
| Backend `tests.py` modules and `frontend/tests/` | Automated fixtures and assertions, including illustrative provider values. | Test-only synthetic records should remain isolated and clearly named; do not delete fixtures merely because they are synthetic. |
| Dashboard/history charts in `frontend/src/app/AppPages.tsx` | Activity/assessment visualizations are based on returned assessment/history records; the Locations radar grid explicitly does not turn availability labels into scores. | No fake environmental series was identified in the inspected dashboard chart paths. Continue to verify every chart’s API source. |

The search was code-oriented and covered the backend app and frontend source. It is not a claim that every free-form text occurrence of “demo” throughout documentation and historical assets has been exhaustively classified.

## Candidate source readiness

These are investigation candidates, not approvals. See [DATA_SOURCES.md](./DATA_SOURCES.md) for the source register.

| Data need | Candidate | Current project evidence | Phase 0 disposition |
|---|---|---|---|
| Historical temperature / humidity | Open-Meteo archive | Provider and persistence path implemented; live retrieval/persistence tested only in isolated memory. | `INTEGRATED — TESTED IN ISOLATED SQLITE`; free API non-commercial only; historical daily means are not assessment eligible pending method review. |
| Current weather / forecast | Open-Meteo forecast | Hourly adapter and separate forecast persistence implemented; live retrieval/persistence tested only in isolated memory. | `INTEGRATED — TESTED IN ISOLATED SQLITE`; no scheduled ingestion; commercial/production approval absent. |
| Official warnings | IMD | No implemented provider/integration identified. | `REQUIRES ACCESS / VERIFICATION` |
| Land surface temperature | NASA MODIS | No ingestion, raster assets, or LST indicator pipeline identified. | `NOT VERIFIED` |
| Vegetation / NDVI | Sentinel-2 or suitable alternative | No band processing or NDVI pipeline identified. | `NOT VERIFIED` |
| Population exposure | WorldPop or suitable alternative | No population model/dataset identified. | `NOT VERIFIED` |
| Administrative boundaries | Authoritative/licensed government source | geoBoundaries India ADM2 candidate assessed: 75 UP spatial matches and valid inspected geometry. The upstream authority/vintage and ODbL obligations remain unresolved. | `BLOCKED — CANDIDATE NOT ACCEPTED; NO DISTRICT COVERAGE CLAIMED` |
| Air-quality context | OpenAQ where coverage exists | No ingestion path identified. | `NOT VERIFIED` |
| Roads/buildings/parks/water | OpenStreetMap | Existing OSM map embed is not an ingested/analysed dataset. | `NOT VERIFIED` for analytical use; attribution/licence workflow required. |

## Data acceptance and transition rules

Before any candidate is integrated, record its official documentation and exact dataset/product, access and authentication, terms/licence/attribution, geographic and temporal coverage, spatial and temporal resolution, update cadence, schema/units, known limitations, sample validation, retrieval time, and intended use.

Do not:

- Use a city representative point as a district polygon.
- Treat air temperature and land-surface temperature as interchangeable.
- Calculate WBGT from temperature and humidity alone.
- Convert missing indicators or coverage labels into numeric values.
- Generate substitute values or silently fall back to demo data on provider failure.
- Label reanalysis/model-derived output as a direct station measurement.
- Publish a vulnerability score or public warning before method/data validation.

Phase 1 was explicitly authorized, but its exit gate is not met. Keep unavailable indicators unavailable until data passes quality, provenance, method-compatibility, licence, and geographic-coverage gates. Open-Meteo's free API is non-commercial only; its paid Professional plan is a possible route, but no subscription is held. Do not claim current district coverage or assessment readiness.

## 2026-11-28 final Phase 1 blocker resolution

- **T116:** Open-Meteo Professional is the recommended paid route for historical/archive commercial use only after procurement and current account terms are verified. WeatherAPI Business is a documented fallback for hourly history. No subscription or integration credential was obtained.
- **T117:** an isolated MySQL 8.0.46 instance passed migrations and 186 focused tests, plus fresh-process restart/persistence and constraint checks. The development database was not touched.
- **T118:** the existing method remains unchanged; daily means remain ineligible.
- **T119:** no boundary source was accepted. GeoBoundaries remains blocked by current-vintage, official-administrative, 75-match discrepancy, and redistribution questions.
- **T120:** demo/preview/setup/E2E and automated fixtures remain classified and retained. Readiness and the UI exclude them.
- **T121:** browser verification passed for empty/unavailable states and showed honest zero-ready/zero-assessment data against isolated MySQL. A live paid-provider chain is not claimed.
