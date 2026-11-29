from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta
import json
import logging
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from apps.datasets.models import DataSource
from apps.datasets.providers.worldpop import WorldPopClient, WorldPopError
from apps.indicators.models import DistrictDemographicProfile

LOGGER = logging.getLogger(__name__)
WORLDPOP_SOURCE_NAME = "WorldPop"
WORLDPOP_DATASET_NAME = "Global2 R2025A"
WORLDPOP_SPATIAL_RESOLUTION = "approximately 100m source grid"


class WorldPopImportError(ValueError):
    def __init__(self, message: str, *, code: str = "WORLDPOP_IMPORT_ERROR"):
        super().__init__(message)
        self.code = code


def _load_district_features(district_names: list[str] | None = None) -> list[dict]:
    data_path = (
        Path(__file__).resolve().parent.parent / "data" / "india_up_adm2.geojson"
    )
    with data_path.open("r", encoding="utf-8") as handle:
        geojson = json.load(handle)
    features = geojson.get("features", [])
    if district_names:
        wanted = {name.strip().lower() for name in district_names if name.strip()}
        features = [
            f
            for f in features
            if f["properties"]["shapeName"].strip().lower() in wanted
        ]
    return features


def get_or_create_worldpop_source() -> DataSource:
    source, _created = DataSource.objects.get_or_create(
        source_name=WORLDPOP_SOURCE_NAME,
        defaults={
            "owner_name": "WorldPop (University of Southampton)",
            "official_url": "https://api.worldpop.org/v3/documentation",
            "licence_terms": "CC BY 4.0; WorldPop Global2 R2025A modelled demographic estimates.",
            "approval_status": "APPROVED",
        },
    )
    if (source.approval_status or "").strip().upper() != "APPROVED":
        raise WorldPopImportError(
            "WorldPop data source exists but is not APPROVED.",
            code="WORLDPOP_SOURCE_NOT_APPROVED",
        )
    return source


def import_worldpop_district_demographics(
    *,
    year: int = 2025,
    district_names: list[str] | None = None,
    force: bool = False,
    cache_days: int = 30,
    max_workers: int = 4,
    client: WorldPopClient | None = None,
) -> dict:
    """Fetch and cache WorldPop Global2 R2025A age-sex estimates for UP ADM2 district polygons."""
    if max_workers < 1 or max_workers > 8:
        raise WorldPopImportError("max_workers must be between 1 and 8.")

    source = get_or_create_worldpop_source()
    features = _load_district_features(district_names)
    now = timezone.now()
    cache_cutoff = now - timedelta(days=cache_days)

    existing_by_id = {
        row.district_id: row
        for row in DistrictDemographicProfile.objects.filter(
            source=source,
            data_year=year,
        )
    }

    to_fetch: list[dict] = []
    cached_skipped = 0
    for feature in features:
        props = feature["properties"]
        district_id = props["shapeID"]
        existing = existing_by_id.get(district_id)
        if (
            not force
            and existing is not None
            and existing.status == "AVAILABLE"
            and existing.retrieved_at >= cache_cutoff
        ):
            cached_skipped += 1
            continue
        to_fetch.append(feature)

    client = client or WorldPopClient()

    def _fetch_one(feature: dict) -> tuple[str, str, dict | None, str | None]:
        props = feature["properties"]
        d_id = props["shapeID"]
        d_name = props["shapeName"]
        try:
            data = client.fetch_polygon_agesex(feature["geometry"], year=year)
            return d_id, d_name, data, None
        except WorldPopError as error:
            LOGGER.warning("WorldPop fetch failed for %s (%s): %s", d_name, d_id, error)
            return d_id, d_name, None, str(error)
        except Exception as error:  # pragma: no cover - defensive boundary
            LOGGER.exception("Unexpected WorldPop error for %s (%s)", d_name, d_id)
            return d_id, d_name, None, str(error)

    fetched_results: list[tuple[str, str, dict | None, str | None]] = []
    if to_fetch:
        with ThreadPoolExecutor(max_workers=min(max_workers, len(to_fetch))) as pool:
            futures = [pool.submit(_fetch_one, feat) for feat in to_fetch]
            for fut in as_completed(futures):
                fetched_results.append(fut.result())

    succeeded = 0
    failed = 0
    retrieved_at = timezone.now()

    with transaction.atomic():
        for d_id, d_name, data, err_msg in fetched_results:
            if data is not None:
                DistrictDemographicProfile.objects.update_or_create(
                    district_id=d_id,
                    source=source,
                    data_year=year,
                    defaults={
                        "district_name": d_name,
                        "dataset_name": WORLDPOP_DATASET_NAME,
                        "spatial_resolution": WORLDPOP_SPATIAL_RESOLUTION,
                        "status": "AVAILABLE",
                        "total_population": data["total_population"],
                        "area_km2": data["area_km2"],
                        "population_density": data["population_density"],
                        "children_population": data["children_population"],
                        "working_age_population": data["working_age_population"],
                        "elderly_population": data["elderly_population"],
                        "children_percentage": data["children_percentage"],
                        "working_age_percentage": data["working_age_percentage"],
                        "elderly_percentage": data["elderly_percentage"],
                        "vulnerable_percentage": data["vulnerable_percentage"],
                        "agesex_coverage": data["agesex_coverage"],
                        "age_sum_difference": data["age_sum_difference"],
                        "band_breakdown": data["band_breakdown"],
                        "error_message": "",
                        "retrieved_at": retrieved_at,
                    },
                )
                succeeded += 1
            else:
                DistrictDemographicProfile.objects.update_or_create(
                    district_id=d_id,
                    source=source,
                    data_year=year,
                    defaults={
                        "district_name": d_name,
                        "dataset_name": WORLDPOP_DATASET_NAME,
                        "spatial_resolution": WORLDPOP_SPATIAL_RESOLUTION,
                        "status": "FAILED",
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
                        "agesex_coverage": None,
                        "age_sum_difference": None,
                        "band_breakdown": {},
                        "error_message": err_msg or "WorldPop request failed.",
                        "retrieved_at": retrieved_at,
                    },
                )
                failed += 1

    return {
        "source": WORLDPOP_SOURCE_NAME,
        "dataset": WORLDPOP_DATASET_NAME,
        "data_year": year,
        "spatial_resolution": WORLDPOP_SPATIAL_RESOLUTION,
        "endpoint": "https://api.worldpop.org/v3/agesex",
        "total_districts": len(features),
        "cached_skipped": cached_skipped,
        "fetched_succeeded": succeeded,
        "fetched_failed": failed,
        "retrieved_at": retrieved_at.isoformat(),
    }
