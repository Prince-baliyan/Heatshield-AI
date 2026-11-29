# Data Sources

**Project:** HeatShield AI
**Status:** Phase 1 provider and boundary source review — research does not equal deployment/legal approval
**Evidence checked:** 2026-11-28
**Purpose:** Record where each input dataset may come from and prevent the implementation from depending on imaginary, inaccessible, or unlicensed APIs.

> The Open-Meteo free API is restricted to non-commercial use and is not approved for commercial deployment. Its paid Professional tier is documented for commercial use and archive/historical requests, but HeatShield has no subscription or API key. A 2021 geoBoundaries gbOpen India ADM2 layer is integrated for Uttar Pradesh district mapping under ODbL 1.0. All district risk zones remain grey because no exact district-linked observations or forecasts are available.

## Phase 1 final blocker review (2026-11-28)

### Provider decision

| Provider | Commercial use | Published limits / paid entry | History | Forecast horizon | Temperature / humidity | India fit and resolution | Reliability / attribution |
|---|---|---|---|---|---|---|---|
| Open-Meteo | Free tier is non-commercial; paid subscription grants commercial use. | Free 10,000/day, 5,000/hour, 600/minute; paid Standard 1M/month, Professional 5M/month, Enterprise 50M+. Historical/archive APIs require Professional or higher. | Historical/archive on paid customer endpoint. | Forecasts and paid ensemble/climate products; global model grid. | Temperature and humidity available by 2 m hourly/daily fields. | Global coverage; resolution approximately 1–2 km regional and 9–11 km global, model-dependent. | 99.9% target on paid dedicated service; CC BY 4.0 underlying data with attribution and modified-data notice. No key held. |
| WeatherAPI.com | Paid API permits commercial use under vendor terms. | Free 100k/month; Starter $7/3M; Pro+ $25/5M; Business $65/10M; Enterprise custom. | Free one day; paid tiers extend to 7 days, 365 days, or hourly history to 2010. | Free 3 days; paid 7–365 days. | Temperature and humidity are in official API products. | Global weather locations; exact model/grid resolution must be verified per endpoint. | Uptime/SLA varies by tier. Vendor says not sole safety-critical source; attribution and caching terms apply. |
| Tomorrow.io | Commercial/enterprise and developer access; exact terms require account-specific review. | Public product advertises developer access and enterprise plans; limits/pricing require a current quote/account. | Historical API advertises hourly/daily data up to 20 years. | Real-time and forecasts advertised up to 14 days. | 60+ weather layers include temperature and humidity. | Global/hyperlocal; exact India grid, resolution and production licence require verification. | Contract/SLA and attribution need account-specific acceptance. |
| OpenWeather | Commercial and enterprise products. | Subscription tiers published under separate One Call/Historical/Maps products; exact limit/price depends on selected product and contract. | Historical products exist; availability and granularity vary by product. | Forecast products exist. | Temperature/humidity/historical fields may be available. | Global coverage; data resolution varies by product/model. | Commercial terms and attribution differ by product; no approval/entitlement obtained. |
| MET Norway | Open data under NLOD 2.0 / CC BY 4.0 for specified products. | Mostly open API access with fair-use/identification requirements; no HeatShield commercial approval/quoting review completed. | Historical products not equivalent to a single API ingestion path; verify each product. | Locationforecast available. | Temperature/humidity fields are available where the product supports them. | Nordic-first coverage; suitability for India and spatial resolution must be verified. | Strong open licence with source credit; no uptime/SLA claimed. |
| India Meteorological Department (IMD) | Official public warnings and climate products; programme-specific terms govern access. | No verified API/data entitlement or commercial limit was found in this review. | Official observations/advisories may exist through public portals/downloads, but product terms and machine access remain unverified. | Bulletins and official short-term forecasts exist. | Temperature/humidity are in some official products. | India authority; exact district/station coverage and data vintage require product-specific verification. | Best authoritative-safety candidate, but unsuitable to claim as a live API until the exact product/terms/API are verified. |

**Recommendation:** keep Open-Meteo for low-friction Phase 1 implementation and as the leading commercial fallback only after a Professional-or-higher entitlement is obtained and legal/product review is completed. WeatherAPI is an acceptable commercial alternative for hourly history, but it is not selected. IMD is the preferred source for official warnings/authoritative observations once a machine-readable product and terms are verified. No subscription was purchased and no provider credential was obtained.

## 1. Source acceptance rules

A dataset may be marked `APPROVED_FOR_MVP` only after the team has:

1. Opened the official source page or obtained the dataset from its owner.
2. Confirmed that the dataset actually contains the required fields and geography.
3. Checked access conditions, licence/terms, attribution, and redistribution restrictions.
4. Recorded its date range, publication/update date, spatial resolution, and known limitations.
5. Tested a small sample and documented its quality.
6. Confirmed that it can be refreshed or clearly labelled as a one-time snapshot.

Do not treat a portal, organisation, map viewer, or research report as proof that a downloadable dataset or public API exists.

## 2. Candidate source register

| Candidate source / owner | Possible relevance | Current status |
|---|---|---|
| Open-Meteo | Historical/forecast temperature, relative humidity, wind | `IMPLEMENTED against free endpoints for isolated verification; paid Professional tier required for commercial historical/archive use; no subscription/key` |
| WeatherAPI.com | Commercial forecast/current weather and historical hourly observations | `ALTERNATIVE VERIFIED AT TERMS/PRICING LEVEL; Business tier advertises history back to 2010; NOT INTEGRATED` |
| NASA LP DAAC MODIS MOD11A2 / VIIRS successor | Land-surface temperature | `PRODUCT METADATA VERIFIED; NOT INTEGRATED; Terra acquisition ceases 2026-12-01` |
| Copernicus Data Space Sentinel-2 | Surface reflectance / vegetation inputs | `COLLECTION METADATA VERIFIED; NOT INTEGRATED; cloud/processing pipeline absent` |
| WorldPop | Gridded population estimates | `CATALOGUE VERIFIED; NOT INTEGRATED; dataset terms and vintage selection pending` |
| OpenAQ | Air-quality measurements | `API DOCUMENTED; API key and station/licence verification required; NOT INTEGRATED` |
| OpenStreetMap | Roads, buildings, facilities, and other features | `ODbL VERIFIED; no analytical data import; feature coverage remains variable` |
| geoBoundaries gbOpen India ADM2 | India district boundaries, source metadata cites Pathways Data / LGDirectory | `INTEGRATED FOR UP MAPPING — 75 validated ADM2 geometries, 2021 represented year, ODbL 1.0. Operational district-name/vintage confirmation remains required; no district weather data or fabricated risk zones` |
| Survey of India / OnlineMaps | Official map products and candidate administrative boundaries | `OFFICIAL MAPPING AGENCY CONFIRMED; no district-specific download/licence/CRS verified; OnlineMaps portal unreachable during check` |
| India Meteorological Department (IMD) | Official weather, climate observations, and warnings | `WEBSITE VERIFIED; exact API/data product and terms NOT VERIFIED` |
| Census of India / ORGI; ISRO/Bhuvan; Google Earth Engine; RMI publications; municipal/state portals | Additional population, geospatial, and methodological candidates | `NOT ASSESSED FOR INTEGRATION; exact product, access, and licence must be checked first` |

### T101 official source verification

| Source and official documentation | Endpoint / format / authentication | Licence, attribution, geography, time and resolution | Limitations and HeatShield integration status |
|---|---|---|---|
| **Open-Meteo historical and forecast** — [historical API docs](https://open-meteo.com/en/docs/historical-weather-api), [forecast docs](https://open-meteo.com/en/docs), [terms](https://open-meteo.com/en/terms), [pricing](https://open-meteo.com/en/pricing) | Free endpoints: historical `https://archive-api.open-meteo.com/v1/archive`, forecast `https://api.open-meteo.com/v1/forecast`, JSON, no key. Paid customer endpoint uses `customer-api.open-meteo.com` and API key; API syntax is documented as otherwise identical. | Underlying weather data CC BY 4.0; attribution and indication of modifications required. Free endpoint is non-commercial only, with published limits below 10,000 calls/day, 5,000/hour, 600/minute and no uptime guarantee. Paid subscriptions grant commercial-use licence and customer endpoint; Standard budget 1M calls/month, Professional 5M/month, Enterprise 50M+/month. Official pricing page says historical/archive, climate, ensemble, and satellite APIs require Professional or higher. Exact Professional price was not exposed in the retrieved pricing content; obtain current checkout/vendor quote. Global model grid, provider-resolved coordinate, exact resolution not consistently provided. Historical daily means and hourly forecast valid times; model cadence varies. | Provider/persistence implementation currently uses free endpoints, not customer endpoint/key. Live retrieval has been verified on an isolated persistent SQLite DB. Free API is **not suitable for commercial deployment**. Paid Professional is a documented possible deployment path, conditional on procurement, subscription, API-key handling, attribution, and legal review. No such entitlement is held or claimed. Historical daily means remain assessment-ineligible. |
| **WeatherAPI.com** — [pricing](https://www.weatherapi.com/pricing), [API terms](https://www.weatherapi.com/terms), [API docs](https://www.weatherapi.com/docs/) | JSON API with account API key. Pricing page lists Free $0/100,000 calls/month (one day history, 3-day forecast); Starter $7/month/3M (7-day history); Pro+ $25/month/5M (1 year history); Business $65/month/10M and hourly history back to 2010. Prices/terms are vendor-published and may change. | API terms permit personal or commercial use under a limited, revocable right; free API use requires WeatherAPI.com attribution. Do not sell its weather data; one key/subscription per application/service. Terms set current-data caching to max 60 minutes and forecast caching to max 24 hours, with no stated history-cache limit; user-facing informational/safety disclaimer is required. | Technically advertises hourly historical series and forecasts, potentially usable for temporal aggregation, but exact scientific compatibility, coverage/resolution, contract obligations, and product response must be reviewed before adoption. Not integrated and not selected. Its terms prohibit using the data as the sole source in safety-critical systems; HeatShield must not treat it as an official warning source. |
| **NASA MODIS LST, MOD11A2 v061** — [NASA Earthdata product page](https://www.earthdata.nasa.gov/data/catalog/lpcloud-mod11a2-061) | LP DAAC/CMR or NASA Earthdata download mechanisms; HDF-EOS granules; Earthdata Login is required for authenticated downloads. | NASA product page states global coverage, 1 km sinusoidal grid, 8-day average, temporal extent from 2000-02-18. EOSDIS open data-use/citation guidance applies; cite the product. | LST is not air temperature. Terra acquisitions are scheduled to cease 2026-12-01; NASA recommends VIIRS VJ221A2 (primary) or VJ121A2 (secondary) alternatives. No download or integration performed. |
| **Copernicus Sentinel-2** — [Copernicus Data Space collection](https://dataspace.copernicus.eu/data-collections/copernicus-sentinel-missions/sentinel-2), [API documentation](https://documentation.dataspace.copernicus.eu/APIs.html) | Data Space OData/other documented APIs and browser; products supplied in Sentinel product formats (SAFE/JP2, with service-specific output formats); account/token required for authenticated API access. | Systematic global mission; 5-day revisit at the equator per the collection page; bands at 10 m, 20 m, and 60 m. Data are stated to be free of charge to public, scientific, and commercial users; retain Copernicus attribution and verify product/service terms for each derived use. | Cloud, shadow, acquisition timing, and product processing affect usable observations. No scene download, cloud-mask processing, NDVI pipeline, or integration performed. |
| **WorldPop population grids** — [official REST data catalogue](https://hub.worldpop.org/rest/data/), [Global2 release statement](https://data.worldpop.org/repo/prj/Global_2015_2030/R2025A/doc/Global2_Release_Statement_R2025A_v1.pdf) | Public JSON metadata endpoint links to downloadable GeoTIFF grids; no API key was observed for catalogue access. | Global2 page describes annual country counts at 100 m and 1 km, global counts at 1 km, for 2015–2030. | Modelled population estimates, not live counts or a census observation. Select country/product, resolution, vintage, and dataset-specific terms before use; no download or integration performed. |
| **OpenAQ v3** — [official API documentation](https://docs.openaq.org/) | `https://api.openaq.org/v3/`; paginated JSON; API key required for API requests. | Multi-country station/measurement inventory; geographic and temporal coverage depends on contributing monitoring networks; resolution is station/instrument-specific. | Terms and licences/attribution may vary by underlying provider and measurement. Confirm station coverage and each source's reuse terms before use; no key, request, or integration was added. |
| **OpenStreetMap** — [copyright/licence and attribution](https://www.openstreetmap.org/copyright), [data export](https://www.openstreetmap.org/export) | OSM data API, Overpass, or planet/regional extracts; `.osm`/PBF/JSON depending on mechanism. Public read services do not require a key but have usage policies; tile services are separate. | Worldwide volunteered geographic data, continuously edited, with feature-level positional detail rather than a single analytical resolution. ODbL 1.0; attribution required, and derived databases may trigger share-alike obligations. | Tag coverage and completeness vary. Do not equate public map tiles with permission for bulk data use. The application map display is not an analytical OSM ingestion; no data import performed. |
| **India ADM2 district candidate** — [geoBoundaries current ADM2 metadata](https://www.geoboundaries.org/api/current/gbOpen/IND/ADM2/), [downloadable simplified GeoJSON](https://www.geoboundaries.org/data/snapshots/1c423398df24ddf6e730b116567d2181c9782778d0459c3f3b76ca2f9f12b6bc/gbOpen/IND/ADM2/geoBoundaries-IND-ADM2_simplified.geojson), [geoBoundaries license guidance](https://www.geoboundaries.org/) | API metadata reports 736 ADM2 units (`District`); its source field is `Pathways Data Pvt. Ltd., lgdirectory.gov.in`, with source URL `https://geonode.pathwaysdata.com/layers/geonode:IND_ADM2`. Direct source metadata host did not resolve during verification. The simplified GeoJSON download returned HTTP 200 and 7,690,941 bytes; it contained 735 features. | Dataset metadata: boundary year/represented year 2021; source-data update date 2023-01-19; dataset-specific license `Open Data Commons Open Database License 1.0` (ODbL), with attribution/share-alike obligations requiring project legal review. GeoJSON declares `urn:ogc:def:crs:OGC:1.3:CRS84` (WGS84 longitude/latitude). `ADM2`, canonical district level. Metadata count and downloaded feature count differ by one. | Geometry validation on all 735 simplified ADM2 geometries found none invalid. The separate geoBoundaries ADM1 state layer (2011 vintage, 36 features, CC BY 2.5 IN) also had no invalid geometries; representative-point overlay selected 75 ADM2 geometries in Uttar Pradesh. This is a candidate coverage check, not an authoritative district join: ADM2 has no parent-state property, multiple outlines cross the old state geometry slightly, and several district names are outdated (e.g. Allahabad/Faizabad/Jyotiba Phule Nagar/Mahamaya Nagar/Kanshiram Nagar/Samli). The underlying source metadata was not independently retrieved, and current official status/licence acceptability is unconfirmed. **Not accepted or integrated**; retain T106/T113 BLOCKED until current authoritative source/vintage and ODbL obligations are approved. |
| **Survey of India / OnlineMaps** — [Survey of India](https://surveyofindia.gov.in/), [OnlineMaps/Open Series Maps portal](https://onlinemaps.surveyofindia.gov.in/) | Survey of India officially identifies itself as the National Mapping Agency and links to the OnlineMaps portal. The portal did not respond during this check; no district-specific download/API or format was verified. | No district product licence, CRS, scale/resolution, temporal vintage, or completeness was verified. | Official source candidate remains unverified as a district data product. No geometry imported; Meerut City remains a representative point only. |
| **India Meteorological Department** — [official IMD website](https://mausam.imd.gov.in/) | Public website is accessible; no authorized machine API or exact observation download mechanism was verified. Auth requirements therefore remain unknown. | India-wide organization; station/grid coverage, temporal resolution, spatial resolution, and update frequency must be verified for a named product. | Website availability is not evidence of a usable API or reuse permission. Access/terms remain unverified; no IMD integration or claim of official observations. |

**Integration boundary:** Open-Meteo is the only provider implemented. The currently used free endpoint is not approved for commercial use. Source approval in the application is only an ingestion gate and does not override provider legal/operational restrictions. WeatherAPI and geoBoundaries are research candidates only; neither is integrated or assessment-ready.

The table distinguishes source research from operational approval; unverified items remain unavailable.

## 3. Source verification register

Create one row per actual dataset. Keep evidence such as official page URL, retrieval date, licence text, and a sample file only where the source terms permit.

| Field | Required value | Code-level record: Open-Meteo historical archive (not source approval) |
|---|---|---|
| `source_id` | Stable internal identifier | `open_meteo_historical_weather` |
| `owner_name` | Publishing authority / data owner | `Open-Meteo` |
| `dataset_name` | Exact dataset title | `Open-Meteo Historical Weather API` and `Open-Meteo Forecast API` |
| `official_url` | Official landing page or documented endpoint | `https://open-meteo.com/en/docs/historical-weather-api`; `https://open-meteo.com/en/docs`; endpoint URLs are in the T101 matrix above |
| `access_method` | Download / documented API / authorised request / manual file | Server-side documented JSON APIs; no API key for free API; paid subscription for commercial use |
| `licence_terms` | Exact licence or terms URL and a short interpretation | [Open-Meteo terms](https://open-meteo.com/en/terms): CC BY 4.0 attribution; free API non-commercial only; paid API subscription for commercial use |
| `geographic_coverage` | Country, state, city, ward, grid, station, or other unit | Importer accepts a city-level area and representative point; live audit found one Meerut City point, with no verified district coverage |
| `spatial_resolution` | Actual unit/resolution; do not infer | Provider-resolved grid coordinate is retained; API response does not provide an exact grid resolution, so it remains unknown |
| `temporal_coverage` | Start/end dates or snapshot date | Caller-selected archive range; live sample covered 2026-11-24 to 2026-11-25 with no missing dates; forecasts are hourly |
| `update_frequency` | Published frequency or `UNKNOWN` | Forecast model update cadence varies; no scheduled refresh or service SLA is configured |
| `retrieved_at` | Date/time the team obtained it | Live API integration verification on 2026-11-28; persisted only in isolated SQLite test databases, including a separate disk-backed verification database |
| `file_format` | CSV, GeoJSON, GeoTIFF, API response, etc. | API JSON response; importer stores derived records and a response hash when run |
| `quality_notes` | Missingness, duplicates, known bias, and validation performed | Provider validates coordinate ranges, response schema, units, dates/times, duplicates, sentinels, numeric ranges, and missing days/values. Historical values are model/reanalysis-derived daily means; exact underlying model/version is not returned. Forecast valid times before retrieval are stored as stale, not current forecast. |
| `approval_status` | `TO_VERIFY`, `TESTED`, `APPROVED_FOR_MVP`, `REJECTED` | `TESTED` for API schema and isolated SQLite persistence only; `NOT APPROVED FOR COMMERCIAL/PRODUCTION USE` |
| `reviewed_by` | Team member | Not recorded |
| `evidence_location` | Path to saved evidence / sample | `backend/apps/datasets/providers/open_meteo.py`, `backend/apps/datasets/services/open_meteo_import.py`, `backend/apps/datasets/services/open_meteo_forecast.py`; tests and live verification recorded in `docs/IMPLEMENTATION_LOG.md`; no raw response is retained in the repository |

## 4. Data acquisition fallback

Use the first feasible option that passes the source acceptance rules:

1. Official documented API, if its existence, access, terms, and response schema are verified.
2. Official downloadable file, if its licence permits the intended use.
3. Authorised data request or a documented manual export, if permitted.
4. A small, manually curated dataset for a controlled demonstration, with provenance and collection date.
5. Synthetic demonstration data only when clearly labelled `SYNTHETIC — NOT OBSERVED`; never present it as a real city measurement.

If a source cannot be verified, leave that indicator unavailable. Do not replace it with a fabricated endpoint or silently scrape a site contrary to its terms.

The current demo provider is explicitly illustrative and does not represent IMD or
other verified observations. Provider selection to `imd` is not a real integration:
the backend currently returns a safe `400` provider-not-implemented error until a
verified provider implementation is approved and tested.

## 5. Data storage and provenance

For every imported dataset, retain:

- Original file or immutable raw snapshot where terms permit.
- Source register entry and licence evidence.
- Retrieval timestamp and source publication date (if supplied).
- Import script/version and transformation notes.
- Validation report and row counts.
- A checksum where practical.
- Link from each derived observation to its source dataset and source record or spatial/time key.

Never overwrite raw data during cleaning. Store cleaned/derived data separately.

## 6. City enablement gate

A city is eligible for an MVP assessment only when:

- Its boundary or analysis units are available and legally usable, or the demo explicitly uses a documented alternative geography.
- Required indicator datasets cover those units sufficiently.
- The selected time periods are compatible or their mismatch is disclosed.
- Missingness and source quality are reported.
- The team can explain the meaning and limitations of the resulting score.

If these conditions are not met, keep the city in `NOT_READY` status and use a clearly labelled synthetic/demo dataset for UI testing only.
