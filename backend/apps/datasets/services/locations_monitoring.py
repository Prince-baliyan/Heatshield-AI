import logging
from datetime import timedelta

from django.core.cache import cache
from django.db import OperationalError, ProgrammingError
from django.utils import timezone

from apps.assessments.models import DistrictAssessment
from apps.datasets.models import Dataset
from apps.datasets.services.open_meteo_district import (
    MIN_VALID_SAMPLES,
    SPATIAL_METHOD,
    DistrictForecastImportError,
    import_open_meteo_district_forecast,
    sample_district_interior_points,
)
from apps.indicators.models import (
    DistrictDemographicProfile,
    DistrictWeatherForecast,
    IndicatorObservation,
)

LOGGER = logging.getLogger(__name__)
FORECAST_FRESH_MAX_AGE = timedelta(hours=6)
REFRESH_COOLDOWN_KEY = "heatshield:locations:weather-refresh-lock:v1"
REFRESH_COOLDOWN_SECONDS = 600

WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow",
    73: "Moderate snow",
    75: "Heavy snow",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

COMPASS_DIRECTIONS = (
    "N",
    "NNE",
    "NE",
    "ENE",
    "E",
    "ESE",
    "SE",
    "SSE",
    "S",
    "SSW",
    "SW",
    "WSW",
    "W",
    "WNW",
    "NW",
    "NNW",
)


def describe_wmo_code(code_value: float | int | None) -> tuple[int | None, str | None]:
    if code_value is None:
        return None, None
    code_int = int(round(float(code_value)))
    label = WMO_WEATHER_CODES.get(code_int, f"WMO code {code_int}")
    return code_int, label


def degrees_to_compass(degrees: float | None) -> str | None:
    if degrees is None:
        return None
    normalized = float(degrees) % 360.0
    index = int((normalized + 11.25) / 22.5) % 16
    return COMPASS_DIRECTIONS[index]


def _serialize_demographics(profile: DistrictDemographicProfile | None) -> dict:
    if profile is None:
        return {
            "status": "UNAVAILABLE",
            "source": "WorldPop Global2 R2025A",
            "dataset": "Global2 R2025A",
            "data_year": 2025,
            "spatial_resolution": "approximately 100m source grid",
            "is_modelled_estimate": True,
            "retrieved_at": None,
            "total_population": None,
            "area_km2": None,
            "population_density": None,
            "children_population": None,
            "working_age_population": None,
            "elderly_population": None,
            "children_percentage": None,
            "working_age_percentage": None,
            "elderly_percentage": None,
            "vulnerable_percentage": None,
        }
    return {
        "status": profile.status,
        "source": profile.source.source_name,
        "dataset": profile.dataset_name,
        "data_year": profile.data_year,
        "spatial_resolution": profile.spatial_resolution,
        "is_modelled_estimate": True,
        "retrieved_at": profile.retrieved_at.isoformat() if profile.retrieved_at else None,
        "total_population": float(profile.total_population) if profile.total_population is not None else None,
        "area_km2": float(profile.area_km2) if profile.area_km2 is not None else None,
        "population_density": float(profile.population_density) if profile.population_density is not None else None,
        "children_population": float(profile.children_population) if profile.children_population is not None else None,
        "working_age_population": float(profile.working_age_population) if profile.working_age_population is not None else None,
        "elderly_population": float(profile.elderly_population) if profile.elderly_population is not None else None,
        "children_percentage": float(profile.children_percentage) if profile.children_percentage is not None else None,
        "working_age_percentage": float(profile.working_age_percentage) if profile.working_age_percentage is not None else None,
        "elderly_percentage": float(profile.elderly_percentage) if profile.elderly_percentage is not None else None,
        "vulnerable_percentage": float(profile.vulnerable_percentage) if profile.vulnerable_percentage is not None else None,
    }


def _heat_risk_from_pair(temp_c: float | None, rh: float | None) -> tuple[str, str, float | None]:
    if temp_c is None or rh is None:
        return "GREY", "No valid data", None
    # Import shared NWS Heat Index calculation lazily to avoid circular imports
    from apps.datasets.views import DistrictRiskView

    hi_c = DistrictRiskView._heat_index_celsius(temp_c, rh)
    if temp_c >= 45 or hi_c >= 51 or (temp_c >= 42 and rh >= 65):
        return "RED", "Extreme", round(hi_c, 1)
    if temp_c >= 40 or hi_c >= 41 or (temp_c >= 38 and rh >= 75):
        return "ORANGE", "High", round(hi_c, 1)
    if temp_c >= 33 or hi_c >= 32 or (temp_c >= 29 and rh >= 70):
        return "YELLOW", "Moderate", round(hi_c, 1)
    return "GREEN", "Low", round(hi_c, 1)


def _freshness_label(retrieved_at, now) -> str:
    if retrieved_at is None:
        return "MISSING"
    if now - retrieved_at <= FORECAST_FRESH_MAX_AGE:
        return "FRESH"
    return "STALE"


def build_locations_monitoring_payload(*, selected_district_id: str | None = None) -> dict:
    """Assemble database-backed live monitoring state for all 75 UP districts."""
    from apps.datasets.views import DistrictRiskView

    geojson, metadata = DistrictRiskView._load_boundaries()
    now = timezone.now()

    latest_retrieved = None
    rows_by_district: dict[str, list[DistrictWeatherForecast]] = {}
    try:
        latest_retrieved = (
            DistrictWeatherForecast.objects.order_by("-retrieved_at")
            .values_list("retrieved_at", flat=True)
            .first()
        )
        if latest_retrieved is not None:
            forecast_rows = (
                DistrictWeatherForecast.objects.select_related("source")
                .filter(
                    retrieved_at=latest_retrieved,
                    valid_at__gte=now - timedelta(minutes=30),
                    valid_at__lte=now + timedelta(hours=36),
                    valid_sample_count__gte=MIN_VALID_SAMPLES,
                )
                .order_by("valid_at", "indicator_code")
            )
            for row in forecast_rows:
                rows_by_district.setdefault(row.district_id, []).append(row)
    except (ProgrammingError, OperationalError):
        latest_retrieved = None
        rows_by_district = {}

    demographics_by_id: dict[str, DistrictDemographicProfile] = {}
    try:
        for profile in DistrictDemographicProfile.objects.select_related("source").filter(data_year=2025):
            demographics_by_id[profile.district_id] = profile
    except (ProgrammingError, OperationalError):
        demographics_by_id = {}

    latest_assessments: dict[str, DistrictAssessment] = {}
    try:
        for run in DistrictAssessment.objects.order_by("-run_at"):
            latest_assessments.setdefault(run.district_id, run)
    except (ProgrammingError, OperationalError):
        latest_assessments = {}

    ground_obs_available = False
    try:
        eligible_observed_ds = Dataset.objects.filter(
            is_active=True,
            data_class="observed",
            source__approval_status__iexact="APPROVED",
        )
        ground_obs_available = IndicatorObservation.objects.filter(
            dataset__in=eligible_observed_ds
        ).exists()
    except (ProgrammingError, OperationalError):
        ground_obs_available = False

    districts_list: list[dict] = []
    timeline_by_district: dict[str, list[dict]] = {}
    fresh_count = 0
    stale_count = 0
    missing_count = 0

    features = geojson.get("features", [])
    for feature in features:
        props = feature["properties"]
        district_id = props["shapeID"]
        district_name = props["shapeName"]
        district_iso = props.get("shapeISO", "IN-UP")

        pts = sample_district_interior_points(feature["geometry"], target=5)
        if pts:
            centroid_lat = round(sum(p[0] for p in pts) / len(pts), 5)
            centroid_lon = round(sum(p[1] for p in pts) / len(pts), 5)
        else:
            centroid_lat = None
            centroid_lon = None

        rows = rows_by_district.get(district_id, [])
        by_time: dict = {}
        for r in rows:
            by_time.setdefault(r.valid_at, {})[r.indicator_code] = r

        sorted_times = sorted(by_time.keys())
        current_time = None
        for vt in sorted_times:
            if vt >= now - timedelta(minutes=30):
                current_time = vt
                break
        if current_time is None and sorted_times:
            current_time = sorted_times[0]

        current_map = by_time.get(current_time, {}) if current_time else {}
        ref_row = next(iter(current_map.values()), None)

        def _val(code: str) -> float | None:
            r = current_map.get(code)
            return float(r.value) if r and r.value is not None else None

        temp_c = _val("AIR_TEMPERATURE")
        app_temp_c = _val("APPARENT_TEMPERATURE")
        rh = _val("RELATIVE_HUMIDITY")
        wind_kmh = _val("WIND_SPEED")
        wind_deg = _val("WIND_DIRECTION")
        precip_mm = _val("PRECIPITATION")
        wmo_raw = _val("WEATHER_CODE")
        wmo_code, wmo_label = describe_wmo_code(wmo_raw)
        wind_compass = degrees_to_compass(wind_deg)

        risk_24 = (
            DistrictRiskView._zone_for_district_rows(
                [r for r in rows if r.valid_at <= now + timedelta(hours=24)],
                latest_retrieved,
                24,
            )
            if rows and latest_retrieved is not None
            else None
        )
        instant_zone, instant_cat, instant_hi = _heat_risk_from_pair(temp_c, rh)

        has_current_weather = temp_c is not None and rh is not None
        row_retrieved = ref_row.retrieved_at if ref_row else None
        if not has_current_weather:
            freshness_status = "MISSING"
            missing_count += 1
        else:
            freshness_status = _freshness_label(row_retrieved, now)
            if freshness_status == "FRESH":
                fresh_count += 1
            else:
                stale_count += 1

        demo_data = _serialize_demographics(demographics_by_id.get(district_id))
        latest_run = latest_assessments.get(district_id)

        districts_list.append(
            {
                "district_id": district_id,
                "district_name": district_name,
                "district_iso": district_iso,
                "state_name": "Uttar Pradesh",
                "centroid_lat": centroid_lat,
                "centroid_lon": centroid_lon,
                "freshness_status": freshness_status,
                "data_status": "AVAILABLE" if has_current_weather else "UNAVAILABLE",
                "data_class": "forecast" if has_current_weather else "unavailable",
                "weather_source": ref_row.source.source_name if ref_row else "Open-Meteo Weather API",
                "weather_timestamp": current_time.isoformat() if current_time else None,
                "retrieved_at": row_retrieved.isoformat() if row_retrieved else None,
                "spatial_method": ref_row.spatial_method if ref_row else SPATIAL_METHOD,
                "sample_point_count": ref_row.sample_point_count if ref_row else len(pts),
                "valid_sample_count": ref_row.valid_sample_count if ref_row else 0,
                "weather": {
                    "temperature_c": round(temp_c, 1) if temp_c is not None else None,
                    "apparent_temperature_c": round(app_temp_c, 1) if app_temp_c is not None else None,
                    "relative_humidity_percent": round(rh, 1) if rh is not None else None,
                    "wind_speed_kmh": round(wind_kmh, 1) if wind_kmh is not None else None,
                    "wind_direction_deg": round(wind_deg) if wind_deg is not None else None,
                    "wind_direction_compass": wind_compass,
                    "precipitation_mm": round(precip_mm, 2) if precip_mm is not None else None,
                    "weather_code": wmo_code,
                    "weather_condition": wmo_label,
                    "heat_index_c": instant_hi,
                },
                "heat_risk": {
                    "risk_zone": risk_24["risk_zone"] if risk_24 else instant_zone,
                    "risk_category": risk_24["risk_category"] if risk_24 else instant_cat,
                    "heat_index_24h_peak_c": risk_24["heat_index_c"] if risk_24 else instant_hi,
                    "peak_temperature_24h_c": risk_24["temperature"] if risk_24 else None,
                    "peak_timestamp_24h": risk_24["forecast_timestamp"] if risk_24 else None,
                },
                "demographics": demo_data,
                "latest_assessment": (
                    {
                        "id": latest_run.id,
                        "status": latest_run.status,
                        "assessment_mode": latest_run.assessment_mode,
                        "risk_zone": latest_run.risk_zone,
                        "risk_category": latest_run.risk_category,
                        "run_at": latest_run.run_at.isoformat(),
                    }
                    if latest_run
                    else None
                ),
            }
        )

        # Build hourly forecast timeline (next 24h) for quick inspection
        timeline_rows: list[dict] = []
        for vt in sorted_times[:24]:
            imap = by_time[vt]
            t_r = imap.get("AIR_TEMPERATURE")
            a_r = imap.get("APPARENT_TEMPERATURE")
            rh_r = imap.get("RELATIVE_HUMIDITY")
            ws_r = imap.get("WIND_SPEED")
            wd_r = imap.get("WIND_DIRECTION")
            pr_r = imap.get("PRECIPITATION")
            wc_r = imap.get("WEATHER_CODE")
            w_int, w_lbl = describe_wmo_code(float(wc_r.value) if wc_r and wc_r.value is not None else None)
            wd_num = float(wd_r.value) if wd_r and wd_r.value is not None else None
            timeline_rows.append(
                {
                    "valid_at": vt.isoformat(),
                    "temperature_c": round(float(t_r.value), 1) if t_r and t_r.value is not None else None,
                    "apparent_temperature_c": round(float(a_r.value), 1) if a_r and a_r.value is not None else None,
                    "relative_humidity_percent": round(float(rh_r.value), 1) if rh_r and rh_r.value is not None else None,
                    "wind_speed_kmh": round(float(ws_r.value), 1) if ws_r and ws_r.value is not None else None,
                    "wind_direction_deg": round(wd_num) if wd_num is not None else None,
                    "wind_direction_compass": degrees_to_compass(wd_num),
                    "precipitation_mm": round(float(pr_r.value), 2) if pr_r and pr_r.value is not None else None,
                    "weather_code": w_int,
                    "weather_condition": w_lbl,
                }
            )
        timeline_by_district[district_id] = timeline_rows

    districts_list.sort(key=lambda d: d["district_name"])

    active_district = None
    if selected_district_id:
        active_district = next(
            (d for d in districts_list if d["district_id"] == selected_district_id),
            None,
        )
    if active_district is None:
        active_district = (
            next((d for d in districts_list if d["district_name"] == "Meerut"), None)
            or (districts_list[0] if districts_list else None)
        )

    active_id = active_district["district_id"] if active_district else None
    overall_freshness = _freshness_label(latest_retrieved, now)

    return {
        "state_name": "Uttar Pradesh",
        "district_count": len(districts_list),
        "fresh_districts_count": fresh_count,
        "stale_districts_count": stale_count,
        "missing_districts_count": missing_count,
        "overall_freshness": overall_freshness,
        "weather_source": "Open-Meteo Weather API",
        "weather_retrieved_at": latest_retrieved.isoformat() if latest_retrieved else None,
        "boundary_metadata": metadata,
        "selected_district_id": active_id,
        "selected_forecast_timeline": timeline_by_district.get(active_id, []) if active_id else [],
        "selected_ground_observations": {
            "status": "AVAILABLE" if ground_obs_available else "UNAVAILABLE",
            "data_class": "observed" if ground_obs_available else "unavailable",
            "note": (
                "Approved ground weather station records are stored for this area."
                if ground_obs_available
                else "No verified ground station observations are stored in IndicatorObservation; Open-Meteo spatial forecasts shown on this page are forecast model outputs and are never labelled as ground observations."
            ),
        },
        "data_classification_notices": {
            "forecast": "Current hour and hourly timeline use persisted Open-Meteo spatial grid forecasts averaged across >= 3 of 5 interior district polygon points.",
            "reanalysis": "Historical reanalysis weather is isolated to Create Assessment historical mode (/v1/archive).",
            "ground_observations": "Ground station observations remain strictly separate and show Unavailable when absent.",
            "demographics": "Population density and age breakdowns are 2025 WorldPop Global2 R2025A modelled estimates (~100m grid) and never alter weather or heat-risk categories.",
            "radar": "Precipitation radar tiles come from RainViewer Weather Maps API and depict rainfall reflectivity only — not heat risk.",
        },
        "districts": districts_list,
        "timelines": timeline_by_district,
        "geojson": geojson,
    }


def refresh_locations_weather_safely(*, force: bool = False) -> dict:
    """Safely refresh all 75 UP districts with cooldown caching so pages never trigger per-render fetches."""
    cached_cooldown = cache.get(REFRESH_COOLDOWN_KEY)
    latest_retrieved = (
        DistrictWeatherForecast.objects.order_by("-retrieved_at")
        .values_list("retrieved_at", flat=True)
        .first()
    )
    now = timezone.now()
    if not force and latest_retrieved and (now - latest_retrieved) <= FORECAST_FRESH_MAX_AGE:
        return {
            "refreshed": False,
            "reason": "Persisted district weather is fresh (within 6 hours).",
            "retrieved_at": latest_retrieved.isoformat(),
            "cooldown_active": bool(cached_cooldown),
        }
    if cached_cooldown is not None:
        return {
            "refreshed": False,
            "reason": "Backend refresh cooldown active (10 minutes) to avoid redundant Open-Meteo calls.",
            "retrieved_at": latest_retrieved.isoformat() if latest_retrieved else None,
            "cooldown_active": True,
        }

    cache.set(REFRESH_COOLDOWN_KEY, now.isoformat(), timeout=REFRESH_COOLDOWN_SECONDS)
    try:
        summary = import_open_meteo_district_forecast(forecast_days=3)
    except DistrictForecastImportError as error:
        cache.delete(REFRESH_COOLDOWN_KEY)
        raise error
    return {
        "refreshed": True,
        "reason": "Open-Meteo 75-district weather feed refreshed successfully.",
        "summary": summary,
        "retrieved_at": summary.get("retrieved_at"),
        "cooldown_active": True,
    }
