# HeatShield AI — Known Limitations

This document records verified scientific, geographic, data, and operational limitations of the HeatShield AI prototype.

## 1. Scientific & Domain Methodology Limitations

- **Provisional Scoring Parameters:** The configured bounds (`AIR_TEMPERATURE`: `25–45 °C`, `RELATIVE_HUMIDITY`: `30–90%`), weights (`0.70` / `0.30`), `100%` minimum coverage rule, and category labels (`illustrative_low`, `illustrative_moderate`, `illustrative_high`) are demonstration assumptions and are **not** scientifically or epidemiologically validated.
- **Daily Mean Temperature & Historical Mode Selection:** `open_meteo_import.py` ingests Open-Meteo `temperature_2m_mean` (24-hour daily mean temperature). Cool-season daily means (such as late-November Meerut observations around `18.0–18.4 °C`) fall below the `25.0 °C` lower bound and are marked `INVALID`, safely returning `INSUFFICIENT_DATA` (`score: null`). Additionally, `assessment_mode="historical"` extends the lookback limit (`HISTORICAL_OBSERVATION_MAX_AGE_DAYS=365`) but always selects the single latest active observation period ordered by `-period_end`; arbitrary user-requested historical date filtering is not implemented, so newer cool-season records take precedence over earlier warm-season records (`2026-06-15`).
- **Intentional Out-of-Bounds Demo Scenario (`hot_dry`):** The `hot_dry` illustrative scenario uses `42.0 °C` and `25.0%` relative humidity. Because `25.0%` is below the `[30, 90]%` bound, `hot_dry` intentionally demonstrates `INSUFFICIENT_DATA` boundary handling rather than producing a score.
- **No Predictive ML / Health Outcomes:** Scoring is strictly deterministic and rule-based. The platform does not forecast weather, predict heat illness/mortality, or replace official IMD advisories or clinical/emergency judgment.

## 2. Geographic & Data Coverage Limitations

- **Single City-Level Point Only:** Only `Meerut` / `Meerut City` is seeded by default with a single OpenStreetMap Nominatim populated-place coordinate (`28.996330, 77.706192`).
- **No Ward Polygons or Boundaries:** Municipal and ward boundary polygons are not stored and are never fabricated. The map uses an OpenStreetMap embed iframe and a conceptual Grid Radar view rather than Leaflet polygon layers.
- **Area Comparison Requires >= 2 Areas:** `/app/compare` requires at least two active areas in the database; with only `Meerut City` configured, the comparison UI shows an informational empty state until additional verified areas are added.
- **Unimplemented Providers:** Selecting `WEATHER_DATA_PROVIDER=imd` returns HTTP `400` because no verified IMD API integration is implemented.

## 3. Technical & Operational Limitations

- **Manual Data Ingestion:** Open-Meteo archive imports run via CLI (`python manage.py import_open_meteo`); no automated background scheduler is enabled.
- **Throttling Cache:** Default Django `LocMemCache` enforces login/registration rate limits per worker process only; multi-worker production deployments require a shared cache (e.g., Redis).
- **Dependency Pinning:** `backend/requirements.txt` specifies compatible version ranges (`>=`) rather than an exact pinned lockfile.
- **Synthetic vs. Observed Schema Distinction:** `Dataset.data_class='observed'` marks records that enter the stored-observation workflow rather than proving an external agency origin; no separate `is_synthetic` database column exists on `DataSource` or `Dataset`. Synthetic E2E fixtures must remain strictly isolated to `heatshield_ai_e2e` and cleaned up after test runs.
- **Frontend & E2E Testing:** TypeScript compilation (`npm run typecheck`), Vite production build (`npm run build`), and 11 Node/`esbuild` tests (`npm test`, covering static SSR states, `area_type` null handling, `retrieved_at` timezone conversion, `standard` scenario/form validation/payload building, and mocked-fetch `api.ts` error handling) run locally without browser or `jsdom` dependencies. Mounted-DOM interactive hook tests (`jsdom`/RTL) are not installed. Real-browser verification was executed via Chrome CDP (`tests/e2e/run_browser_test.js` and `tests/e2e/run_extended_browser_test.js`) against `heatshield_ai_e2e` in Parts 5–6 (prior to Part 7's minimal HTML export template/context addition, which is covered by Django `AssessmentExportAPITests`).
