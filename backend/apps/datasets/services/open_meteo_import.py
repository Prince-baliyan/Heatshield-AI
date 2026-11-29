import hashlib
import json
import logging
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.utils import timezone

from apps.cities.models import Area
from apps.datasets.models import DataIngestionRun, DataSource, Dataset
from apps.datasets.providers.open_meteo import OpenMeteoError, OpenMeteoProvider
from apps.indicators.models import IndicatorObservation
from urllib.request import urlopen


LOGGER = logging.getLogger(__name__)

VARIABLE_UNITS = {
    "AIR_TEMPERATURE": "degree_celsius",
    "RELATIVE_HUMIDITY": "percent",
    "WIND_SPEED": "kilometer_per_hour",
}
REQUIRED_HISTORICAL_INDICATORS = ("AIR_TEMPERATURE", "RELATIVE_HUMIDITY")


class OpenMeteoImportError(ValueError):
    def __init__(self, message, *, code="OPEN_METEO_IMPORT_ERROR"):
        super().__init__(message)
        self.code = code


def fetch_open_meteo_daily(latitude, longitude, period_start, period_end):
    try:
        return OpenMeteoProvider(opener=urlopen).fetch_historical_daily(
            latitude,
            longitude,
            period_start,
            period_end,
            timezone="Asia/Kolkata",
        )
    except OpenMeteoError as error:
        raise OpenMeteoImportError(str(error), code=error.code) from error


def import_open_meteo_period(
    *,
    area_id,
    period_start,
    period_end,
    latitude=None,
    longitude=None,
    source_id=None,
    dry_run=False,
):
    area = Area.objects.select_related("city").filter(pk=area_id).first()
    if area is None:
        raise OpenMeteoImportError("Area does not exist.")
    if area.area_type != "city":
        raise OpenMeteoImportError("The import currently supports city-level areas only.")
    if period_end < period_start:
        raise OpenMeteoImportError("Period end cannot precede period start.")
    if period_end > timezone.localdate():
        raise OpenMeteoImportError("Future-dated periods are not supported.")

    if latitude is None:
        latitude = area.latitude
    if longitude is None:
        longitude = area.longitude
    if latitude is None or longitude is None:
        raise OpenMeteoImportError(
            "A representative latitude and longitude are required before import."
        )

    source = (
        DataSource.objects.filter(pk=source_id).first()
        if source_id is not None
        else DataSource.objects.filter(
            source_name__iexact="Open-Meteo Weather API",
            approval_status__iexact="APPROVED",
        ).first()
    )
    if source is None:
        raise OpenMeteoImportError("Approved Open-Meteo source was not found.")

    if source.approval_status.strip().upper() != "APPROVED":
        raise OpenMeteoImportError(
            "Open-Meteo source is not approved for ingestion.",
            code="OPEN_METEO_SOURCE_NOT_APPROVED",
        )

    run = None
    if not dry_run:
        run = DataIngestionRun.objects.create(
            source=source,
            area=area,
            operation="historical",
        )
    try:
        provider_result = fetch_open_meteo_daily(
            latitude,
            longitude,
            period_start,
            period_end,
        )
    except OpenMeteoImportError as error:
        if run is not None:
            run.status = "FAILED"
            run.completed_at = timezone.now()
            run.error_code = error.code
            run.message = str(error)
            run.diagnostics = {"provider_error": str(error)}
            run.records_invalid = 1
            run.save()
        LOGGER.error(
            "Open-Meteo historical import failed for area %s: %s",
            area.pk,
            error,
        )
        raise

    body = provider_result["response_body"]
    url = provider_result["request_url"]
    response_hash = hashlib.sha256(body).hexdigest()
    records = provider_result["records"]
    missing_dates = provider_result["missing_dates"]
    if not records:
        error = OpenMeteoImportError(
            "Open-Meteo returned no daily records.",
            code="OPEN_METEO_EMPTY_RESPONSE",
        )
        if run is not None:
            run.status = "FAILED"
            run.completed_at = timezone.now()
            run.error_code = error.code
            run.message = str(error)
            run.diagnostics = {"provider_error": str(error)}
            run.save()
        raise error

    retrieved_at = timezone.now()
    measurement_fingerprint = hashlib.sha256(
        json.dumps(
            [
                {
                    "date": record["date"].isoformat(),
                    "source_record_id": record["source_record_id"],
                    "values": {
                        indicator_code: (
                            str(value) if value is not None else None
                        )
                        for indicator_code, value in sorted(
                            record["values"].items()
                        )
                    },
                }
                for record in records
            ],
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    dataset_name = (
        f"Open-Meteo Daily Archive - Area {area.pk} - "
        f"{period_start.isoformat()} to {period_end.isoformat()} - "
        f"{measurement_fingerprint[:16]}"
    )
    notes = (
        "Open-Meteo historical archive API; provider-computed daily means for "
        "2 m temperature and relative humidity; model/reanalysis-derived "
        "(the response does not identify a fixed model or version), "
        "not direct station measurements. No additional temporal aggregation "
        "was applied. Assessment eligibility remains disabled pending review "
        "of daily-mean compatibility with the assessment method. "
        "The API provides no native record ID; the ISO date is used as the "
        "stable source/time key. "
        f"Requested coordinates "
        f"{provider_result['requested_coordinates']['latitude']},"
        f"{provider_result['requested_coordinates']['longitude']}; API-resolved "
        f"coordinates {provider_result['resolved_coordinates']['latitude']},"
        f"{provider_result['resolved_coordinates']['longitude']}; timezone "
        f"{provider_result['timezone']}; endpoint {provider_result['endpoint']}."
    )
    imported = 0
    stored = 0
    skipped_existing = 0
    skipped_missing = 0
    records_received = sum(len(record["values"]) for record in records)

    try:
        with transaction.atomic():
            dataset, created = Dataset.objects.get_or_create(
                source=source,
                dataset_name=dataset_name,
                defaults={
                    "data_class": "derived",
                    "spatial_resolution": "city-level model grid point",
                    "published_at": period_end,
                    "coverage_start": period_start,
                    "coverage_end": period_end,
                    "retrieved_at": retrieved_at,
                    "file_hash": response_hash,
                    "transformation_notes": notes,
                    "is_active": True,
                    "assessment_eligible": False,
                },
            )
            dataset.full_clean()
            for record in records:
                observation_date = record["date"]
                for indicator_code, raw_value in record["values"].items():
                    unit = VARIABLE_UNITS.get(indicator_code)
                    if unit is None:
                        raise OpenMeteoImportError(
                            f"Unsupported Open-Meteo indicator {indicator_code}.",
                            code="OPEN_METEO_UNSUPPORTED_INDICATOR",
                        )
                    if raw_value is None:
                        skipped_missing += 1
                        continue
                    _observation, created_observation = (
                        IndicatorObservation.objects.get_or_create(
                            area=area,
                            dataset=dataset,
                            indicator_code=indicator_code,
                            period_start=observation_date,
                            period_end=observation_date,
                            defaults={
                                "source_record_id": record["source_record_id"],
                                "retrieved_at": retrieved_at,
                                "raw_value_numeric": raw_value,
                                "raw_unit": unit,
                                "quality_status": "VALID",
                                "notes": notes,
                            },
                        )
                    )
                    if created_observation:
                        imported += 1
                        stored += 1
                    else:
                        skipped_existing += 1
            skipped_missing += (
                len(missing_dates) * len(REQUIRED_HISTORICAL_INDICATORS)
            )
            if run is not None:
                run.dataset = dataset
                run.request_url = url
                run.response_hash = response_hash
                run.records_received = records_received
                run.records_created = stored
                run.records_skipped = skipped_existing + skipped_missing
                run.status = "PARTIAL" if skipped_missing else "SUCCEEDED"
                run.completed_at = timezone.now()
                run.message = (
                    "Import completed with missing provider values."
                    if skipped_missing
                    else "Import completed."
                )
                run.diagnostics = {
                    "attempts": provider_result["attempts"],
                    "missing_values": skipped_missing,
                    "missing_dates": [
                        missing_date.isoformat() for missing_date in missing_dates
                    ],
                    "requested_coordinates": {
                        key: str(value)
                        for key, value in provider_result[
                            "requested_coordinates"
                        ].items()
                    },
                    "resolved_coordinates": {
                        key: str(value)
                        for key, value in provider_result[
                            "resolved_coordinates"
                        ].items()
                    },
                    "timezone": provider_result["timezone"],
                }
                run.save()
            if dry_run:
                transaction.set_rollback(True)
    except (
        DjangoValidationError,
        DatabaseError,
        IntegrityError,
        OpenMeteoImportError,
    ) as error:
        if run is not None:
            run.status = "FAILED"
            run.completed_at = timezone.now()
            run.error_code = getattr(
                error,
                "code",
                "OPEN_METEO_PERSISTENCE_ERROR",
            )
            run.message = str(error)
            run.diagnostics = {"persistence_error": str(error)}
            run.save()
        LOGGER.exception(
            "Open-Meteo historical persistence failed for area %s.",
            area.pk,
        )
        raise OpenMeteoImportError(
            "Validated Open-Meteo data could not be persisted.",
            code=getattr(error, "code", "OPEN_METEO_PERSISTENCE_ERROR"),
        ) from error

    return {
        "area": area.area_name,
        "dataset": dataset.dataset_name,
        "dataset_id": None if dry_run else dataset.pk,
        "dataset_created": created,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "latitude": str(latitude),
        "longitude": str(longitude),
        "api_resolved_latitude": str(
            provider_result["resolved_coordinates"]["latitude"]
        ),
        "api_resolved_longitude": str(
            provider_result["resolved_coordinates"]["longitude"]
        ),
        "imported": imported,
        "stored": stored,
        "skipped_existing": skipped_existing,
        "skipped_missing": skipped_missing,
        "dry_run": dry_run,
        "source": source.source_name,
        "licence": source.licence_terms,
        "request_url": url,
        "ingestion_run_id": run.pk if run is not None else None,
        "data_class": "derived",
    }
