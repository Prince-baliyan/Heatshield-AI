# Predictive heat early-warning methodology

**Status:** No warning/advisory method implemented; methodology proposal only. Phase 1 now provides forecast retrieval and persistence, but no HeatShield-generated alert is supported.

## Terminology and separation

The initial method, if approved, should be an explainable, versioned **forecast-based advisory rule system**, not machine learning unless a real trained and validated model is later developed. Keep official IMD warning records separate from HeatShield-generated advisory categories.

The existing historical assessment engine is deterministic and provisional. It is not a forecast engine, and its thresholds must not be presented as validated public-warning thresholds.

## Required forecast record

For each provider value, preserve provider/source and dataset, location/geographic applicability, variable, numeric value, unit, forecast issue/retrieval time, valid time, resolution, quality status, and transformation details. Distinguish forecast values from measured observations and historical reanalysis.

## Rule-engine gates

Before generating an advisory, validate:

- Provider response schema, coordinates, units, values, and timestamps.
- Forecast freshness and valid-time range.
- Geographic coverage and area applicability.
- Required-variable completeness and compatible temporal periods.
- Versioned threshold configuration and methodology version.
- Missing, stale, contradictory, or out-of-range values.

If any required gate fails, show `unavailable` or a partial-data explanation and do not generate a valid-looking alert. Report the source, retrieval/issue time, validity interval, contributing variables, and limitations alongside any advisory.

## Threshold and alert policy

Investigate authoritative, regionally applicable threshold guidance before defining categories. If local thresholds are not validated, label any experimental categories as provisional application advisories, not official warnings. Store the configuration/method version used for each generated alert, plus generation time, validity, explanation, actions, expiry/update state, and history.

Suppress duplicates and expire or supersede alerts deterministically. Keep official warnings, if legally and technically integrated, in separate records with original attribution and validity timestamps.

## Current blockers

Phase 1 adds manual hourly Open-Meteo forecast retrieval and separate forecast storage, exercised only in isolated in-memory SQLite. There is no scheduled processing, alert history, validated local threshold, or verified IMD integration. Open-Meteo's free API is non-commercial only; production/commercial use is not approved. No alert should be issued until these blockers and the method gates above are resolved.

No Phase 3 implementation is authorized until Phase 1 is complete and the methodology has been reviewed.
