"""Statewide district heat-hazard and demographic vulnerability assessment engine."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.assessments.models import DistrictAssessment
from apps.cities.models import Area
from apps.datasets.providers.open_meteo import (
    ARCHIVE_ENDPOINT,
    FORECAST_ENDPOINT,
    OpenMeteoError,
    OpenMeteoProvider,
)
from apps.datasets.services.open_meteo_district import (
    MIN_VALID_SAMPLES,
    SPATIAL_METHOD,
    sample_district_interior_points,
)
from apps.indicators.models import (
    DistrictDemographicProfile,
    DistrictWeatherForecast,
    IndicatorObservation,
)


BOUNDARY_PATH = (
    Path(__file__).resolve().parent.parent
    / "datasets"
    / "data"
    / "india_up_adm2.geojson"
)
BOUNDARY_META_PATH = BOUNDARY_PATH.with_suffix(".metadata.json")
STATE_NAME = "Uttar Pradesh"
METHOD_VERSION = "district-heat-hazard-v1"


@lru_cache(maxsize=1)
def _load_district_catalogue() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    with BOUNDARY_PATH.open("r", encoding="utf-8") as handle:
        geojson = json.load(handle)
    with BOUNDARY_META_PATH.open("r", encoding="utf-8") as handle:
        metadata = json.load(handle)

    items: list[dict[str, Any]] = []
    for feature in geojson.get("features", []):
        props = feature.get("properties", {})
        district_id = str(props.get("shapeID", "")).strip()
        district_name = str(props.get("shapeName", "")).strip()
        district_iso = str(props.get("shapeISO", "")).strip()
        pts = sample_district_interior_points(feature.get("geometry", {}))
        center_pt = pts[len(pts) // 2] if pts else (None, None)
        items.append(
            {
                "district_id": district_id,
                "district_name": district_name,
                "district_iso": district_iso,
                "state_name": STATE_NAME,
                "sample_points": pts,
                "sample_point_count": len(pts),
                "centroid_lat": center_pt[0],
                "centroid_lon": center_pt[1],
            }
        )
    items.sort(key=lambda item: item["district_name"].lower())
    return items, metadata


def get_district_entry(district_id: str) -> dict[str, Any] | None:
    items, _meta = _load_district_catalogue()
    cleaned = (district_id or "").strip()
    return next((item for item in items if item["district_id"] == cleaned), None)


def compute_heat_index_celsius(temp_c: float, rh_percent: float) -> float:
    """NWS Steadman/Rothfusz Heat Index in degrees Celsius."""
    temp_f = temp_c * 9.0 / 5.0 + 32.0
    steadman_f = 0.5 * (
        temp_f + 61.0 + ((temp_f - 68.0) * 1.2) + (rh_percent * 0.094)
    )
    hi_f = steadman_f
    if (steadman_f + temp_f) / 2.0 >= 80.0:
        hi_f = (
            -42.379
            + 2.04901523 * temp_f
            + 10.14333127 * rh_percent
            - 0.22475541 * temp_f * rh_percent
            - 0.00683783 * temp_f * temp_f
            - 0.05481717 * rh_percent * rh_percent
            + 0.00122874 * temp_f * temp_f * rh_percent
            + 0.00085282 * temp_f * rh_percent * rh_percent
            - 0.00000199 * temp_f * temp_f * rh_percent * rh_percent
        )
        if rh_percent < 13.0 and 80.0 <= temp_f <= 112.0:
            hi_f -= ((13.0 - rh_percent) / 4.0) * (
                (17.0 - abs(temp_f - 95.0)) / 17.0
            ) ** 0.5
        elif rh_percent > 85.0 and 80.0 <= temp_f <= 87.0:
            hi_f += ((rh_percent - 85.0) / 10.0) * ((87.0 - temp_f) / 5.0)
    return (hi_f - 32.0) * 5.0 / 9.0


def classify_heat_hazard(temp_c: float, rh_percent: float) -> dict[str, Any]:
    """Classify environmental thermal stress using NWS Heat Index and provisional bounds."""
    hi_c = compute_heat_index_celsius(temp_c, rh_percent)
    if temp_c >= 45.0 or hi_c >= 51.0 or (temp_c >= 42.0 and rh_percent >= 65.0):
        zone, category = "RED", "Extreme"
    elif temp_c >= 40.0 or hi_c >= 41.0 or (temp_c >= 38.0 and rh_percent >= 75.0):
        zone, category = "ORANGE", "High"
    elif temp_c >= 33.0 or hi_c >= 32.0 or (temp_c >= 29.0 and rh_percent >= 70.0):
        zone, category = "YELLOW", "Moderate"
    else:
        zone, category = "GREEN", "Low"

    risk_score = None
    if 25.0 <= temp_c <= 45.0 and 30.0 <= rh_percent <= 90.0:
        t_norm = (temp_c - 25.0) / 20.0
        rh_norm = (rh_percent - 30.0) / 60.0
        risk_score = round((0.70 * t_norm + 0.30 * rh_norm) * 100.0, 2)

    return {
        "heat_index_c": round(hi_c, 1),
        "risk_zone": zone,
        "risk_category": category,
        "risk_score": risk_score,
    }


def recommendations_for_hazard(
    risk_zone: str,
    *,
    vulnerable_pct: float | None = None,
) -> list[dict[str, str]]:
    """Build deterministic heat-safety recommendations anchored strictly to hazard level."""
    base_by_zone = {
        "RED": [
            {
                "priority": "high",
                "title": "Extreme heat hazard advisory",
                "recommendation_text": (
                    "Activate emergency cooling shelters, restrict peak midday outdoor labor, "
                    "and distribute hydration supplies across high-exposure wards."
                ),
            },
            {
                "priority": "high",
                "title": "Protect heat-sensitive groups",
                "recommendation_text": (
                    "Coordinate community health outreach for infants, children, and elderly residents."
                ),
            },
        ],
        "ORANGE": [
            {
                "priority": "high",
                "title": "High heat exposure precautions",
                "recommendation_text": (
                    "Reschedule strenuous outdoor activities to early morning or evening and "
                    "verify drinking-water stations."
                ),
            },
            {
                "priority": "medium",
                "title": "Check vulnerable households",
                "recommendation_text": (
                    "Issue targeted guidance to schools, clinics, and elder-care facilities."
                ),
            },
        ],
        "YELLOW": [
            {
                "priority": "medium",
                "title": "Moderate thermal stress monitoring",
                "recommendation_text": (
                    "Maintain routine hydration access, shaded rest areas, and forecast tracking."
                ),
            },
        ],
        "GREEN": [
            {
                "priority": "low",
                "title": "Low thermal hazard — routine preparedness",
                "recommendation_text": (
                    "Current thermal conditions remain below moderate heat-stress thresholds; "
                    "continue standard forecast monitoring."
                ),
            },
        ],
    }
    recs = list(
        base_by_zone.get(
            risk_zone,
            [
                {
                    "priority": "medium",
                    "title": "Insufficient data for hazard action",
                    "recommendation_text": (
                        "Verify upstream weather ingestion before issuing heat-action measures."
                    ),
                }
            ],
        )
    )
    if risk_zone != "GREY" and vulnerable_pct is not None:
        recs.append(
            {
                "priority": "low",
                "title": "Demographic planning context (exposure only)",
                "recommendation_text": (
                    f"Modelled WorldPop estimates indicate {vulnerable_pct:.1f}% vulnerable-age share "
                    "(ages 0–14 and 60+); age share informs outreach priority without altering the "
                    "environmental heat-risk category."
                ),
            }
        )
    return recs


def _demographic_snapshot(district_id: str) -> dict[str, Any]:
    profile = (
        DistrictDemographicProfile.objects.select_related("source")
        .filter(district_id=district_id, data_year=2025)
        .first()
    )
    if profile is None or profile.status != "AVAILABLE":
        return {
            "demographic_status": profile.status if profile else "UNAVAILABLE",
            "total_population": None,
            "population_density": None,
            "children_population": None,
            "working_age_population": None,
            "elderly_population": None,
            "children_percentage": None,
            "working_age_percentage": None,
            "elderly_percentage": None,
            "vulnerable_percentage": None,
            "demographic_source": profile.source.source_name if profile else "WorldPop",
            "demographic_year": 2025,
            "demographic_retrieved_at": profile.retrieved_at if profile else None,
        }
    return {
        "demographic_status": profile.status,
        "total_population": profile.total_population,
        "population_density": profile.population_density,
        "children_population": profile.children_population,
        "working_age_population": profile.working_age_population,
        "elderly_population": profile.elderly_population,
        "children_percentage": profile.children_percentage,
        "working_age_percentage": profile.working_age_percentage,
        "elderly_percentage": profile.elderly_percentage,
        "vulnerable_percentage": profile.vulnerable_percentage,
        "demographic_source": f"{profile.source.source_name} ({profile.dataset_name}, {profile.spatial_resolution})",
        "demographic_year": profile.data_year,
        "demographic_retrieved_at": profile.retrieved_at,
    }


def _evaluate_forecast_mode(district: dict[str, Any], horizon_hours: int) -> dict[str, Any]:
    now = timezone.now()
    latest_retrieved = (
        DistrictWeatherForecast.objects.filter(district_id=district["district_id"])
        .order_by("-retrieved_at")
        .values_list("retrieved_at", flat=True)
        .first()
    )
    if latest_retrieved is None:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": "Open-Meteo Weather API",
            "spatial_method": SPATIAL_METHOD,
            "sample_point_count": district["sample_point_count"],
            "valid_sample_count": 0,
            "readiness_details": {
                "forecast_ready": False,
                "blocker": f"No persisted Open-Meteo spatial forecasts exist for {district['district_name']}.",
            },
            "warnings": [
                f"No persisted spatial forecast records exist for {district['district_name']}; INSUFFICIENT_DATA returned."
            ],
        }

    rows = list(
        DistrictWeatherForecast.objects.select_related("source").filter(
            district_id=district["district_id"],
            retrieved_at=latest_retrieved,
            valid_at__gte=now,
            valid_at__lte=now + timedelta(hours=horizon_hours),
            quality_status="VALID",
        )
    )
    by_valid_at: dict[Any, dict[str, DistrictWeatherForecast]] = {}
    for row in rows:
        if row.value is None:
            continue
        by_valid_at.setdefault(row.valid_at, {})[row.indicator_code] = row

    candidates = []
    for valid_at, indicators in by_valid_at.items():
        temp_row = indicators.get("AIR_TEMPERATURE")
        rh_row = indicators.get("RELATIVE_HUMIDITY")
        if temp_row is None or rh_row is None:
            continue
        min_samples = min(temp_row.valid_sample_count, rh_row.valid_sample_count)
        if min_samples < MIN_VALID_SAMPLES:
            continue
        t_val = float(temp_row.value)
        rh_val = float(rh_row.value)
        hazard = classify_heat_hazard(t_val, rh_val)
        app_row = indicators.get("APPARENT_TEMPERATURE")
        wind_row = indicators.get("WIND_SPEED")
        candidates.append(
            (
                hazard["heat_index_c"],
                t_val,
                rh_val,
                valid_at,
                hazard,
                temp_row,
                app_row,
                wind_row,
                min_samples,
                max(temp_row.sample_point_count, rh_row.sample_point_count),
            )
        )

    if not candidates:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": "Open-Meteo Weather API",
            "weather_retrieved_at": latest_retrieved,
            "spatial_method": SPATIAL_METHOD,
            "sample_point_count": district["sample_point_count"],
            "valid_sample_count": 0,
            "readiness_details": {
                "forecast_ready": False,
                "blocker": (
                    f"Fewer than {MIN_VALID_SAMPLES} coincident interior forecast samples "
                    f"available inside the next {horizon_hours}h window."
                ),
            },
            "warnings": [
                f"Coincident valid forecast samples (< {MIN_VALID_SAMPLES}) were insufficient for {horizon_hours}h assessment."
            ],
        }

    (
        _hi,
        t_val,
        rh_val,
        peak_valid_at,
        hazard,
        ref_row,
        app_row,
        wind_row,
        min_samples,
        sample_pts,
    ) = max(candidates, key=lambda item: (item[0], item[1], item[2]))

    coverage = round((min_samples / max(1, sample_pts)) * 100.0, 2)
    quality = "VALID" if min_samples >= sample_pts else "PARTIAL"
    return {
        "status": "SCORED",
        "data_class": "forecast",
        "data_coverage": Decimal(str(coverage)),
        "data_quality": quality,
        "temperature_c": Decimal(str(round(t_val, 2))),
        "apparent_temperature_c": (
            Decimal(str(round(float(app_row.value), 2)))
            if app_row and app_row.value is not None
            else Decimal(str(hazard["heat_index_c"]))
        ),
        "relative_humidity_percent": Decimal(str(round(rh_val, 2))),
        "wind_speed_kmh": (
            Decimal(str(round(float(wind_row.value), 2)))
            if wind_row and wind_row.value is not None
            else None
        ),
        "heat_index_c": Decimal(str(hazard["heat_index_c"])),
        "risk_score": (
            Decimal(str(hazard["risk_score"]))
            if hazard["risk_score"] is not None
            else None
        ),
        "risk_zone": hazard["risk_zone"],
        "risk_category": hazard["risk_category"],
        "weather_source": f"{ref_row.source.source_name} ({FORECAST_ENDPOINT})",
        "weather_timestamp": peak_valid_at,
        "weather_retrieved_at": latest_retrieved,
        "spatial_method": ref_row.spatial_method,
        "sample_point_count": sample_pts,
        "valid_sample_count": min_samples,
        "readiness_details": {
            "forecast_ready": True,
            "horizon_hours": horizon_hours,
        },
        "warnings": [
            f"Forecast-based assessment using {horizon_hours}h Open-Meteo spatial grid output ({min_samples}/{sample_pts} interior points); not ground station measurements.",
            "Environmental heat hazard is classified separately from WorldPop demographic vulnerability.",
        ],
    }


def _evaluate_historical_mode(
    district: dict[str, Any],
    observation_date: date | None,
    *,
    provider: OpenMeteoProvider | None = None,
) -> dict[str, Any]:
    lat = district["centroid_lat"]
    lon = district["centroid_lon"]
    if lat is None or lon is None:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": f"Open-Meteo Historical Archive ({ARCHIVE_ENDPOINT})",
            "spatial_method": "district_interior_centroid",
            "sample_point_count": 0,
            "valid_sample_count": 0,
            "readiness_details": {"historical_ready": False, "blocker": "Missing district centroid coordinates."},
            "warnings": ["District polygon centroid unavailable for historical retrieval."],
        }

    target_date = observation_date or (timezone.localdate() - timedelta(days=2))
    if target_date >= timezone.localdate():
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": f"Open-Meteo Historical Archive ({ARCHIVE_ENDPOINT})",
            "spatial_method": "district_interior_centroid",
            "sample_point_count": 1,
            "valid_sample_count": 0,
            "readiness_details": {
                "historical_ready": False,
                "blocker": "Historical reanalysis mode requires a completed past calendar date.",
            },
            "warnings": ["Historical date must precede the current local date."],
        }

    client = provider or OpenMeteoProvider()
    retrieved_at = timezone.now()
    try:
        result = client.fetch_historical_hourly(
            lat,
            lon,
            target_date,
            target_date,
            timezone="Asia/Kolkata",
        )
    except OpenMeteoError as error:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": f"Open-Meteo Historical Archive ({ARCHIVE_ENDPOINT})",
            "weather_retrieved_at": retrieved_at,
            "spatial_method": "district_interior_centroid",
            "sample_point_count": 1,
            "valid_sample_count": 0,
            "readiness_details": {
                "historical_ready": False,
                "blocker": f"Historical reanalysis unavailable for {target_date.isoformat()}: {error}",
            },
            "warnings": [
                f"Historical reanalysis could not be retrieved for {district['district_name']} ({target_date.isoformat()}): {error}"
            ],
        }

    complete_hours = []
    for rec in result["records"]:
        vals = rec["values"]
        if vals.get("AIR_TEMPERATURE") is None or vals.get("RELATIVE_HUMIDITY") is None:
            continue
        t_val = float(vals["AIR_TEMPERATURE"])
        rh_val = float(vals["RELATIVE_HUMIDITY"])
        hazard = classify_heat_hazard(t_val, rh_val)
        complete_hours.append((hazard["heat_index_c"], t_val, rh_val, rec["valid_at"], hazard, vals))

    if not complete_hours:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "MISSING",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": f"Open-Meteo Historical Archive ({ARCHIVE_ENDPOINT})",
            "weather_retrieved_at": retrieved_at,
            "spatial_method": "district_interior_centroid",
            "sample_point_count": 1,
            "valid_sample_count": 0,
            "readiness_details": {
                "historical_ready": False,
                "blocker": f"Open-Meteo returned no complete hourly reanalysis values on {target_date.isoformat()}.",
            },
            "warnings": [
                f"Historical reanalysis records on {target_date.isoformat()} contained missing temperature or humidity."
            ],
        }

    _hi, t_val, rh_val, peak_valid_at, hazard, vals = max(
        complete_hours, key=lambda item: (item[0], item[1], item[2])
    )
    app_val = vals.get("APPARENT_TEMPERATURE")
    wind_val = vals.get("WIND_SPEED")
    return {
        "status": "SCORED",
        "data_class": "historical_reanalysis",
        "data_coverage": Decimal("100.00"),
        "data_quality": "VALID",
        "temperature_c": Decimal(str(round(t_val, 2))),
        "apparent_temperature_c": (
            Decimal(str(round(float(app_val), 2)))
            if app_val is not None
            else Decimal(str(hazard["heat_index_c"]))
        ),
        "relative_humidity_percent": Decimal(str(round(rh_val, 2))),
        "wind_speed_kmh": (
            Decimal(str(round(float(wind_val), 2))) if wind_val is not None else None
        ),
        "heat_index_c": Decimal(str(hazard["heat_index_c"])),
        "risk_score": (
            Decimal(str(hazard["risk_score"]))
            if hazard["risk_score"] is not None
            else None
        ),
        "risk_zone": hazard["risk_zone"],
        "risk_category": hazard["risk_category"],
        "weather_source": f"Open-Meteo Historical Archive ({ARCHIVE_ENDPOINT})",
        "weather_timestamp": peak_valid_at,
        "weather_retrieved_at": retrieved_at,
        "spatial_method": "district_interior_centroid",
        "sample_point_count": 1,
        "valid_sample_count": 1,
        "readiness_details": {
            "historical_ready": True,
            "observation_date": target_date.isoformat(),
        },
        "warnings": [
            f"Modelled historical reanalysis from Open-Meteo Archive API ({target_date.isoformat()} peak hour at district centroid {lat}, {lon}); not direct ground station measurements.",
            "Environmental heat hazard is classified separately from WorldPop demographic vulnerability.",
        ],
    }


def _evaluate_observational_mode(district: dict[str, Any]) -> dict[str, Any]:
    max_age = getattr(settings, "MAX_OBSERVATION_AGE_DAYS", 7)
    today = timezone.localdate()
    matching_areas = list(
        Area.objects.select_related("city").filter(
            city__status="ACTIVE",
            city__name__iexact=district["district_name"],
        )
    )
    if not matching_areas:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": "Ground Observations (not configured for district)",
            "spatial_method": "district_station_observations",
            "sample_point_count": 0,
            "valid_sample_count": 0,
            "readiness_details": {
                "observational_ready": False,
                "blocker": (
                    f"No active ground-observation area is configured for {district['district_name']}. "
                    "Forecast and reanalysis records are never treated as ground observations."
                ),
            },
            "warnings": [
                f"No ground observation stations/datasets exist for {district['district_name']}; INSUFFICIENT_DATA returned."
            ],
        }

    area = matching_areas[0]
    fresh_obs = list(
        IndicatorObservation.objects.select_related("dataset", "dataset__source").filter(
            area=area,
            indicator_code__in=("AIR_TEMPERATURE", "RELATIVE_HUMIDITY"),
            dataset__is_active=True,
            dataset__assessment_eligible=True,
            dataset__data_class="observed",
            dataset__source__approval_status__iexact="APPROVED",
            quality_status="VALID",
            period_end__lte=today,
            period_end__gte=today - timedelta(days=max_age),
        )
    )
    temp_obs = next((o for o in fresh_obs if o.indicator_code == "AIR_TEMPERATURE"), None)
    rh_obs = next((o for o in fresh_obs if o.indicator_code == "RELATIVE_HUMIDITY"), None)
    if temp_obs is None or rh_obs is None or temp_obs.period_end != rh_obs.period_end:
        return {
            "status": "INSUFFICIENT_DATA",
            "data_class": "unavailable",
            "data_coverage": Decimal("0.00"),
            "data_quality": "UNAVAILABLE",
            "risk_zone": "GREY",
            "risk_category": "No valid data",
            "weather_source": f"Ground Observations ({area.area_name})",
            "spatial_method": "area_station_observation",
            "sample_point_count": 1,
            "valid_sample_count": 0,
            "readiness_details": {
                "observational_ready": False,
                "blocker": (
                    f"{district['district_name']} has no fresh, aligned, assessment-eligible ground "
                    "observation dataset (data_class='observed', assessment_eligible=true). "
                    "Forecast and reanalysis records are excluded by policy."
                ),
            },
            "warnings": [
                f"Observational mode returned INSUFFICIENT_DATA for {district['district_name']} because no eligible fresh observed dataset exists."
            ],
        }

    t_val = float(temp_obs.raw_value_numeric)
    rh_val = float(rh_obs.raw_value_numeric)
    hazard = classify_heat_hazard(t_val, rh_val)
    return {
        "status": "SCORED",
        "data_class": "observed",
        "data_coverage": Decimal("100.00"),
        "data_quality": "VALID",
        "temperature_c": Decimal(str(round(t_val, 2))),
        "apparent_temperature_c": Decimal(str(hazard["heat_index_c"])),
        "relative_humidity_percent": Decimal(str(round(rh_val, 2))),
        "wind_speed_kmh": None,
        "heat_index_c": Decimal(str(hazard["heat_index_c"])),
        "risk_score": (
            Decimal(str(hazard["risk_score"]))
            if hazard["risk_score"] is not None
            else None
        ),
        "risk_zone": hazard["risk_zone"],
        "risk_category": hazard["risk_category"],
        "weather_source": f"{temp_obs.dataset.source.source_name} / {temp_obs.dataset.dataset_name}",
        "weather_timestamp": temp_obs.dataset.retrieved_at,
        "weather_retrieved_at": temp_obs.retrieved_at or temp_obs.dataset.retrieved_at,
        "spatial_method": "area_station_observation",
        "sample_point_count": 1,
        "valid_sample_count": 1,
        "readiness_details": {"observational_ready": True, "area_id": area.pk},
        "warnings": [
            f"Verified ground observations ({temp_obs.period_start} to {temp_obs.period_end})."
        ],
    }


def list_state_districts(state_name: str = STATE_NAME) -> dict[str, Any]:
    """Return all 75 Uttar Pradesh districts with forecast and WorldPop availability flags."""
    items, metadata = _load_district_catalogue()
    now = timezone.now()
    latest_ret = (
        DistrictWeatherForecast.objects.order_by("-retrieved_at")
        .values_list("retrieved_at", flat=True)
        .first()
    )
    forecast_ids: set[str] = set()
    if latest_ret is not None:
        forecast_ids = set(
            DistrictWeatherForecast.objects.filter(
                retrieved_at=latest_ret,
                quality_status="VALID",
                valid_at__gte=now,
                valid_sample_count__gte=MIN_VALID_SAMPLES,
            ).values_list("district_id", flat=True)
        )
    demo_by_id = {
        profile.district_id: profile.status
        for profile in DistrictDemographicProfile.objects.filter(data_year=2025)
    }

    districts = [
        {
            "district_id": item["district_id"],
            "district_name": item["district_name"],
            "district_iso": item["district_iso"],
            "state_name": item["state_name"],
            "centroid_lat": item["centroid_lat"],
            "centroid_lon": item["centroid_lon"],
            "sample_point_count": item["sample_point_count"],
            "forecast_available": item["district_id"] in forecast_ids,
            "demographic_status": demo_by_id.get(item["district_id"], "UNAVAILABLE"),
            "ground_observation_ready": False,
        }
        for item in items
    ]
    return {
        "states": [
            {
                "name": STATE_NAME,
                "district_count": len(districts),
            }
        ],
        "selected_state": state_name or STATE_NAME,
        "boundary_source": metadata.get("source_name", "geoBoundaries ADM2"),
        "districts": districts,
    }


def preview_district_assessment(
    district_id: str,
    *,
    horizon_hours: int = 24,
) -> dict[str, Any]:
    """Build real-data weather, demographic, and mode-readiness preview for a district."""
    district = get_district_entry(district_id)
    if district is None:
        raise ValueError("Unknown district_id for Uttar Pradesh ADM2.")

    forecast_eval = _evaluate_forecast_mode(district, horizon_hours)
    demo = _demographic_snapshot(district["district_id"])
    obs_eval = _evaluate_observational_mode(district)
    return {
        "state_name": STATE_NAME,
        "district_id": district["district_id"],
        "district_name": district["district_name"],
        "district_iso": district["district_iso"],
        "centroid_lat": district["centroid_lat"],
        "centroid_lon": district["centroid_lon"],
        "horizon_hours": horizon_hours,
        "forecast_preview": {
            "status": forecast_eval["status"],
            "data_class": forecast_eval["data_class"],
            "data_coverage": float(forecast_eval["data_coverage"]) if forecast_eval.get("data_coverage") is not None else 0.0,
            "data_quality": forecast_eval["data_quality"],
            "temperature_c": float(forecast_eval["temperature_c"]) if forecast_eval.get("temperature_c") is not None else None,
            "apparent_temperature_c": float(forecast_eval["apparent_temperature_c"]) if forecast_eval.get("apparent_temperature_c") is not None else None,
            "relative_humidity_percent": float(forecast_eval["relative_humidity_percent"]) if forecast_eval.get("relative_humidity_percent") is not None else None,
            "wind_speed_kmh": float(forecast_eval["wind_speed_kmh"]) if forecast_eval.get("wind_speed_kmh") is not None else None,
            "heat_index_c": float(forecast_eval["heat_index_c"]) if forecast_eval.get("heat_index_c") is not None else None,
            "risk_zone": forecast_eval["risk_zone"],
            "risk_category": forecast_eval["risk_category"],
            "risk_score": float(forecast_eval["risk_score"]) if forecast_eval.get("risk_score") is not None else None,
            "weather_source": forecast_eval.get("weather_source", "Open-Meteo Weather API"),
            "weather_timestamp": forecast_eval["weather_timestamp"].isoformat() if forecast_eval.get("weather_timestamp") else None,
            "weather_retrieved_at": forecast_eval["weather_retrieved_at"].isoformat() if forecast_eval.get("weather_retrieved_at") else None,
            "spatial_method": forecast_eval.get("spatial_method", SPATIAL_METHOD),
            "sample_point_count": forecast_eval.get("sample_point_count", 0),
            "valid_sample_count": forecast_eval.get("valid_sample_count", 0),
        },
        "demographics": {
            "status": demo["demographic_status"],
            "source": demo["demographic_source"],
            "data_year": demo["demographic_year"],
            "retrieved_at": demo["demographic_retrieved_at"].isoformat() if demo.get("demographic_retrieved_at") else None,
            "total_population": float(demo["total_population"]) if demo["total_population"] is not None else None,
            "population_density": float(demo["population_density"]) if demo["population_density"] is not None else None,
            "children_population": float(demo["children_population"]) if demo["children_population"] is not None else None,
            "working_age_population": float(demo["working_age_population"]) if demo["working_age_population"] is not None else None,
            "elderly_population": float(demo["elderly_population"]) if demo["elderly_population"] is not None else None,
            "children_percentage": float(demo["children_percentage"]) if demo["children_percentage"] is not None else None,
            "working_age_percentage": float(demo["working_age_percentage"]) if demo["working_age_percentage"] is not None else None,
            "elderly_percentage": float(demo["elderly_percentage"]) if demo["elderly_percentage"] is not None else None,
            "vulnerable_percentage": float(demo["vulnerable_percentage"]) if demo["vulnerable_percentage"] is not None else None,
        },
        "readiness": {
            "forecast_ready": forecast_eval["status"] == "SCORED",
            "historical_ready": district["centroid_lat"] is not None,
            "observational_ready": obs_eval["status"] == "SCORED",
            "observational_reason": obs_eval["readiness_details"].get("blocker"),
        },
    }


def create_district_assessment(
    *,
    district_id: str,
    user: Any,
    assessment_mode: str = "forecast",
    horizon_hours: int = 24,
    observation_date: date | None = None,
    provider: OpenMeteoProvider | None = None,
) -> DistrictAssessment:
    """Compute and persist a statewide district assessment across Forecast, Historical, or Observational modes."""
    district = get_district_entry(district_id)
    if district is None:
        raise ValueError("Unknown district_id for Uttar Pradesh ADM2.")

    if assessment_mode == "forecast":
        eval_data = _evaluate_forecast_mode(district, horizon_hours)
        stored_horizon = horizon_hours
        stored_obs_date = None
    elif assessment_mode == "historical":
        eval_data = _evaluate_historical_mode(
            district, observation_date, provider=provider
        )
        stored_horizon = None
        stored_obs_date = observation_date or (timezone.localdate() - timedelta(days=2))
    elif assessment_mode == "observational":
        eval_data = _evaluate_observational_mode(district)
        stored_horizon = None
        stored_obs_date = observation_date
    else:
        raise ValueError(f"Unsupported district assessment_mode: {assessment_mode!r}")

    demo = _demographic_snapshot(district["district_id"])
    vuln_pct = (
        float(demo["vulnerable_percentage"])
        if demo["vulnerable_percentage"] is not None
        else None
    )
    recommendations = recommendations_for_hazard(
        eval_data["risk_zone"], vulnerable_pct=vuln_pct
    )

    with transaction.atomic():
        run = DistrictAssessment.objects.create(
            user=user,
            state_name=STATE_NAME,
            district_id=district["district_id"],
            district_name=district["district_name"],
            district_iso=district["district_iso"],
            assessment_mode=assessment_mode,
            horizon_hours=stored_horizon,
            observation_date=stored_obs_date,
            status=eval_data["status"],
            method_version=METHOD_VERSION,
            data_class=eval_data["data_class"],
            data_coverage=eval_data["data_coverage"],
            data_quality=eval_data["data_quality"],
            temperature_c=eval_data.get("temperature_c"),
            apparent_temperature_c=eval_data.get("apparent_temperature_c"),
            relative_humidity_percent=eval_data.get("relative_humidity_percent"),
            wind_speed_kmh=eval_data.get("wind_speed_kmh"),
            heat_index_c=eval_data.get("heat_index_c"),
            risk_score=eval_data.get("risk_score"),
            risk_zone=eval_data["risk_zone"],
            risk_category=eval_data["risk_category"],
            weather_source=eval_data.get("weather_source", ""),
            weather_timestamp=eval_data.get("weather_timestamp"),
            weather_retrieved_at=eval_data.get("weather_retrieved_at"),
            spatial_method=eval_data.get("spatial_method", ""),
            sample_point_count=eval_data.get("sample_point_count", 0),
            valid_sample_count=eval_data.get("valid_sample_count", 0),
            demographic_status=demo["demographic_status"],
            total_population=demo["total_population"],
            population_density=demo["population_density"],
            children_population=demo["children_population"],
            working_age_population=demo["working_age_population"],
            elderly_population=demo["elderly_population"],
            children_percentage=demo["children_percentage"],
            working_age_percentage=demo["working_age_percentage"],
            elderly_percentage=demo["elderly_percentage"],
            vulnerable_percentage=demo["vulnerable_percentage"],
            demographic_source=demo["demographic_source"],
            demographic_year=demo["demographic_year"],
            demographic_retrieved_at=demo["demographic_retrieved_at"],
            recommendations=recommendations,
            warnings=eval_data.get("warnings", []),
            readiness_details=eval_data.get("readiness_details", {}),
            run_at=timezone.now(),
        )
    return run
