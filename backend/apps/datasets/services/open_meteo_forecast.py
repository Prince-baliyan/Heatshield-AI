from datetime import timedelta
import hashlib
import logging
import os

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import DatabaseError, transaction
from django.utils import timezone

from apps.cities.models import Area
from apps.datasets.models import DataIngestionRun, DataSource
from apps.datasets.providers.open_meteo import OpenMeteoError, OpenMeteoProvider
from apps.indicators.models import WeatherForecast


LOGGER = logging.getLogger(__name__)
FORECAST_UNITS = {
    "AIR_TEMPERATURE": "degree_celsius",
    "RELATIVE_HUMIDITY": "percent",
    "APPARENT_TEMPERATURE": "degree_celsius",
    "WIND_SPEED": "kilometer_per_hour",
}


class OpenMeteoForecastImportError(ValueError):
    def __init__(self, message, *, code="OPEN_METEO_FORECAST_IMPORT_ERROR"):
        super().__init__(message)
        self.code = code


def import_open_meteo_forecast(
    *,
    area_id,
    source_id=None,
    latitude=None,
    longitude=None,
    timezone_name="Asia/Kolkata",
    forecast_days=7,
    provider=None,
    force=False,
):
    area = Area.objects.select_related("city").filter(pk=area_id).first()
    if area is None:
        raise OpenMeteoForecastImportError(
            "Area does not exist.",
            code="OPEN_METEO_AREA_NOT_FOUND",
        )
    if area.area_type != "city":
        raise OpenMeteoForecastImportError(
            "Forecast import currently supports city-level areas only.",
            code="OPEN_METEO_UNSUPPORTED_AREA",
        )
    latitude = area.latitude if latitude is None else latitude
    longitude = area.longitude if longitude is None else longitude
    if latitude is None or longitude is None:
        raise OpenMeteoForecastImportError(
            "A representative latitude and longitude are required before import.",
            code="OPEN_METEO_COORDINATES_REQUIRED",
        )

    source_query = DataSource.objects.filter(
        source_name__iexact="Open-Meteo Weather API",
        approval_status__iexact="APPROVED",
    )
    source = (
        source_query.filter(pk=source_id).first()
        if source_id is not None
        else source_query.first()
    )
    if source is None or source.approval_status.strip().upper() != "APPROVED":
        raise OpenMeteoForecastImportError(
            "Approved Open-Meteo source was not found.",
            code="OPEN_METEO_SOURCE_NOT_APPROVED",
        )

    provider = provider or OpenMeteoProvider()
    ingestion_run = DataIngestionRun.objects.create(
        source=source,
        area=area,
        operation="forecast",
    )
    try:
        result = provider.fetch_forecast_hourly(
            latitude,
            longitude,
            timezone=timezone_name,
            forecast_days=forecast_days,
        )
    except OpenMeteoError as error:
        ingestion_run.status = "FAILED"
        ingestion_run.completed_at = timezone.now()
        ingestion_run.error_code = error.code
        ingestion_run.message = str(error)
        ingestion_run.records_invalid = 1
        ingestion_run.diagnostics = {"provider_error": str(error)}
        ingestion_run.save()
        LOGGER.error(
            "Open-Meteo forecast import failed for area %s: %s",
            area.pk,
            error,
        )
        raise OpenMeteoForecastImportError(
            str(error),
            code=error.code,
        ) from error

    retrieved_at = timezone.now()
    response_hash = hashlib.sha256(result["response_body"]).hexdigest()
    active_codes = tuple(
        code
        for code in FORECAST_UNITS
        if any(code in rec["values"] for rec in result["records"])
    ) or tuple(FORECAST_UNITS)
    records_received = len(result["records"]) * len(active_codes)

    if not force:
        latest_existing_run = (
            DataIngestionRun.objects.filter(
                area=area,
                source=source,
                operation="forecast",
                status__in=("SUCCEEDED", "PARTIAL"),
                response_hash=response_hash,
            )
            .exclude(pk=ingestion_run.pk)
            .order_by("-completed_at", "-pk")
            .first()
        )
        if (
            latest_existing_run is not None
            and WeatherForecast.objects.filter(ingestion_run=latest_existing_run).exists()
        ):
            ingestion_run.request_url = result["request_url"]
            ingestion_run.response_hash = response_hash
            ingestion_run.records_received = records_received
            ingestion_run.records_created = 0
            ingestion_run.records_skipped = records_received
            ingestion_run.status = "SUCCEEDED"
            ingestion_run.completed_at = timezone.now()
            ingestion_run.message = (
                "Identical Open-Meteo forecast payload already persisted; duplicate import skipped."
            )
            ingestion_run.diagnostics = {
                "duplicate_skipped": True,
                "existing_ingestion_run_id": latest_existing_run.pk,
                "attempts": result["attempts"],
            }
            ingestion_run.save()
            existing_latest_retrieved = (
                WeatherForecast.objects.filter(ingestion_run=latest_existing_run)
                .order_by("-retrieved_at")
                .values_list("retrieved_at", flat=True)
                .first()
            )
            return {
                "area": area.area_name,
                "ingestion_run_id": latest_existing_run.pk,
                "records_received": records_received,
                "records_created": 0,
                "records_missing": 0,
                "records_stale": 0,
                "duplicate_skipped": True,
                "status": "SUCCEEDED",
                "timezone": result["timezone"],
                "retrieved_at": (
                    existing_latest_retrieved.isoformat()
                    if existing_latest_retrieved
                    else retrieved_at.isoformat()
                ),
                "valid_start": result["records"][0]["valid_at"].isoformat(),
                "valid_end": result["records"][-1]["valid_at"].isoformat(),
                "response_hash": response_hash,
                "source": source.source_name,
            }

    records_created = 0
    missing_count = 0
    stale_count = 0
    valid_future_count = 0
    notes = (
        "Open-Meteo forecast model output; valid time is distinct from retrieval "
        "time and these rows are not observations or assessment inputs. "
        f"Timezone {result['timezone']}; requested coordinates "
        f"{result['requested_coordinates']['latitude']},"
        f"{result['requested_coordinates']['longitude']}; API-resolved "
        f"coordinates {result['resolved_coordinates']['latitude']},"
        f"{result['resolved_coordinates']['longitude']}; endpoint "
        f"{result['endpoint']}."
    )

    try:
        with transaction.atomic():
            for record in result["records"]:
                for indicator_code, unit in FORECAST_UNITS.items():
                    if indicator_code not in record["values"] and indicator_code not in active_codes:
                        continue
                    value = record["values"].get(indicator_code)
                    quality_status = "VALID" if value is not None else "MISSING"
                    if value is None:
                        missing_count += 1
                    elif record["valid_at"] <= retrieved_at:
                        quality_status = "STALE"
                        stale_count += 1
                    else:
                        valid_future_count += 1
                    forecast = WeatherForecast(
                        area=area,
                        source=source,
                        ingestion_run=ingestion_run,
                        indicator_code=indicator_code,
                        value=value,
                        unit=unit,
                        valid_at=record["valid_at"],
                        retrieved_at=retrieved_at,
                        source_record_id=(
                            f"{indicator_code}:{record['source_record_id']}"
                        ),
                        spatial_resolution=result["spatial_resolution"],
                        quality_status=quality_status,
                        transformation_notes=notes,
                    )
                    forecast.save()
                    records_created += 1

            ingestion_run.request_url = result["request_url"]
            ingestion_run.response_hash = response_hash
            ingestion_run.records_received = records_received
            ingestion_run.records_created = records_created
            ingestion_run.records_skipped = missing_count + stale_count
            has_partial = missing_count > 0 or valid_future_count == 0
            ingestion_run.status = "PARTIAL" if has_partial else "SUCCEEDED"
            ingestion_run.completed_at = timezone.now()
            ingestion_run.message = (
                "Forecast retrieval persisted with missing or no future values."
                if has_partial
                else "Forecast retrieval persisted."
            )
            ingestion_run.diagnostics = {
                "attempts": result["attempts"],
                "missing_values": missing_count,
                "past_valid_time_values": stale_count,
                "valid_future_values": valid_future_count,
                "timezone": result["timezone"],
                "requested_coordinates": {
                    key: str(value)
                    for key, value in result["requested_coordinates"].items()
                },
                "resolved_coordinates": {
                    key: str(value)
                    for key, value in result["resolved_coordinates"].items()
                },
            }
            ingestion_run.save()
    except (DjangoValidationError, DatabaseError) as error:
        ingestion_run.status = "FAILED"
        ingestion_run.completed_at = timezone.now()
        ingestion_run.error_code = "OPEN_METEO_PERSISTENCE_ERROR"
        ingestion_run.message = "Validated forecast data could not be persisted."
        ingestion_run.diagnostics = {"persistence_error": str(error)}
        ingestion_run.save()
        LOGGER.exception(
            "Open-Meteo forecast persistence failed for area %s.",
            area.pk,
        )
        raise OpenMeteoForecastImportError(
            "Validated forecast data could not be persisted.",
            code="OPEN_METEO_PERSISTENCE_ERROR",
        ) from error

    return {
        "area": area.area_name,
        "ingestion_run_id": ingestion_run.pk,
        "records_received": records_received,
        "records_created": records_created,
        "records_missing": missing_count,
        "records_stale": stale_count,
        "duplicate_skipped": False,
        "status": ingestion_run.status,
        "timezone": result["timezone"],
        "retrieved_at": retrieved_at.isoformat(),
        "valid_start": result["records"][0]["valid_at"].isoformat(),
        "valid_end": result["records"][-1]["valid_at"].isoformat(),
        "response_hash": response_hash,
        "source": source.source_name,
    }


def ensure_area_forecast_fresh(area, *, force=False):
    """Refresh Open-Meteo forecasts when missing or past DATA_REFRESH_MINUTES outside production."""
    environment = str(getattr(settings, "HEATSHIELD_ENVIRONMENT", "development")).strip().lower()
    if environment == "production":
        return None
    provider_name = os.getenv("WEATHER_DATA_PROVIDER", "open_meteo").strip().lower()
    if provider_name != "open_meteo":
        return None
    if area.area_type != "city" or area.latitude is None or area.longitude is None:
        return None

    now = timezone.now()
    refresh_minutes = getattr(settings, "DATA_REFRESH_MINUTES", 60)
    cutoff = now - timedelta(minutes=refresh_minutes)

    if not force:
        latest_forecast_ts = (
            WeatherForecast.objects.filter(area=area)
            .order_by("-retrieved_at")
            .values_list("retrieved_at", flat=True)
            .first()
        )
        if latest_forecast_ts is not None and latest_forecast_ts > cutoff:
            has_future_valid = WeatherForecast.objects.filter(
                area=area,
                retrieved_at=latest_forecast_ts,
                quality_status="VALID",
                valid_at__gt=now,
            ).exists()
            if has_future_valid:
                return None

        latest_run = (
            DataIngestionRun.objects.filter(
                area=area,
                operation="forecast",
                status__in=("SUCCEEDED", "PARTIAL"),
                completed_at__isnull=False,
            )
            .order_by("-completed_at")
            .first()
        )
        if latest_run is not None and latest_run.completed_at > cutoff:
            return None

    return import_open_meteo_forecast(area_id=area.pk, force=force)
