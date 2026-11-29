import json
import logging
import math
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from django.db import transaction
from django.utils import timezone

from apps.datasets.models import DataSource
from apps.datasets.providers.open_meteo import OpenMeteoError, OpenMeteoProvider
from apps.indicators.models import DistrictWeatherForecast

LOGGER = logging.getLogger(__name__)
SPATIAL_METHOD = "interior_grid_mean_5pt"
TARGET_SAMPLE_POINTS = 5
MIN_VALID_SAMPLES = 3
BATCH_SIZE = 50
DISTRICT_INDICATORS = {
    "AIR_TEMPERATURE": "degree_celsius",
    "RELATIVE_HUMIDITY": "percent",
    "APPARENT_TEMPERATURE": "degree_celsius",
    "WIND_SPEED": "kilometer_per_hour",
    "WIND_DIRECTION": "degree",
    "PRECIPITATION": "millimeter",
    "WEATHER_CODE": "wmo_code",
}
OPTIONAL_DISTRICT_INDICATORS = {
    "APPARENT_TEMPERATURE",
    "WIND_SPEED",
    "WIND_DIRECTION",
    "PRECIPITATION",
    "WEATHER_CODE",
}


def _aggregate_district_indicator(indicator_code: str, values: list[Decimal]) -> Decimal:
    if indicator_code == "WIND_DIRECTION":
        sin_sum = sum(math.sin(math.radians(float(v))) for v in values)
        cos_sum = sum(math.cos(math.radians(float(v))) for v in values)
        if abs(sin_sum) < 1e-12 and abs(cos_sum) < 1e-12:
            deg = float(values[0]) % 360.0
        else:
            deg = math.degrees(math.atan2(sin_sum, cos_sum)) % 360.0
        return Decimal(str(round(deg, 2))).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    if indicator_code == "WEATHER_CODE":
        codes = [int(round(float(v))) for v in values]
        counts = Counter(codes)
        # Mode first, breaking ties by higher WMO code (more active weather)
        best_code = max(counts.keys(), key=lambda c: (counts[c], c))
        return Decimal(best_code).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    return (sum(values, Decimal("0")) / Decimal(len(values))).quantize(
        Decimal("0.0001"),
        rounding=ROUND_HALF_UP,
    )


class DistrictForecastImportError(ValueError):
    def __init__(self, message, *, code="DISTRICT_FORECAST_IMPORT_ERROR"):
        super().__init__(message)
        self.code = code


def _point_in_ring(x: float, y: float, ring: list[list[float]]) -> bool:
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > y) != (yj > y)) and (
            x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-15) + xi
        ):
            inside = not inside
        j = i
    return inside


def _point_in_polygon(x: float, y: float, coordinates: list[list[list[float]]]) -> bool:
    if not coordinates or not _point_in_ring(x, y, coordinates[0]):
        return False
    return not any(_point_in_ring(x, y, hole) for hole in coordinates[1:])


def _point_in_geometry(x: float, y: float, geometry: dict) -> bool:
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates", [])
    if geom_type == "Polygon":
        return _point_in_polygon(x, y, coords)
    if geom_type == "MultiPolygon":
        return any(_point_in_polygon(x, y, poly) for poly in coords)
    return False


def sample_district_interior_points(
    geometry: dict,
    *,
    target: int = TARGET_SAMPLE_POINTS,
) -> list[tuple[float, float]]:
    """Sample deterministic interior (lat, lon) grid points strictly inside a district polygon."""
    if geometry.get("type") == "Polygon":
        polys = [geometry["coordinates"]]
    else:
        polys = geometry.get("coordinates", [])
    all_pts = [pt for poly in polys for ring in poly for pt in ring]
    if not all_pts:
        return []
    min_lon = min(pt[0] for pt in all_pts)
    max_lon = max(pt[0] for pt in all_pts)
    min_lat = min(pt[1] for pt in all_pts)
    max_lat = max(pt[1] for pt in all_pts)

    best: list[tuple[float, float]] = []
    for grid_n in (3, 5, 7, 11):
        candidates: list[tuple[float, float]] = []
        for ix in range(grid_n):
            for iy in range(grid_n):
                lon = min_lon + (ix + 0.5) / grid_n * (max_lon - min_lon)
                lat = min_lat + (iy + 0.5) / grid_n * (max_lat - min_lat)
                if _point_in_geometry(lon, lat, geometry):
                    candidates.append((round(lat, 5), round(lon, 5)))
        if len(candidates) >= target:
            step = len(candidates) / target
            return [candidates[int(i * step)] for i in range(target)]
        if len(candidates) > len(best):
            best = candidates
    return best


def _load_district_geojson() -> dict:
    data_path = (
        Path(__file__).resolve().parent.parent / "data" / "india_up_adm2.geojson"
    )
    with data_path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def import_open_meteo_district_forecast(
    *,
    district_names: list[str] | None = None,
    forecast_days: int = 2,
    timezone_name: str = "Asia/Kolkata",
    provider: OpenMeteoProvider | None = None,
) -> dict:
    """Fetch Open-Meteo grid forecasts across interior district points and persist spatial means."""
    source = DataSource.objects.filter(
        source_name__iexact="Open-Meteo Weather API",
        approval_status__iexact="APPROVED",
    ).first()
    if source is None:
        raise DistrictForecastImportError(
            "Approved Open-Meteo source was not found.",
            code="OPEN_METEO_SOURCE_NOT_APPROVED",
        )

    geojson = _load_district_geojson()
    features = geojson.get("features", [])
    if district_names:
        wanted = {name.strip().lower() for name in district_names if name.strip()}
        features = [
            f
            for f in features
            if f["properties"]["shapeName"].strip().lower() in wanted
        ]

    district_samples: list[dict] = []
    flat_coords: list[tuple[float, float]] = []
    for feature in features:
        props = feature["properties"]
        pts = sample_district_interior_points(feature["geometry"])
        start_idx = len(flat_coords)
        flat_coords.extend(pts)
        district_samples.append(
            {
                "district_id": props["shapeID"],
                "district_name": props["shapeName"],
                "points": pts,
                "slice": (start_idx, len(flat_coords)),
            }
        )

    provider = provider or OpenMeteoProvider()
    point_results: list[dict] = []
    try:
        for offset in range(0, len(flat_coords), BATCH_SIZE):
            chunk = flat_coords[offset : offset + BATCH_SIZE]
            point_results.extend(
                provider.fetch_forecast_hourly_batch(
                    chunk,
                    timezone=timezone_name,
                    forecast_days=forecast_days,
                )
            )
    except OpenMeteoError as error:
        raise DistrictForecastImportError(str(error), code=error.code) from error

    retrieved_at = timezone.now()
    rows_to_create: list[DistrictWeatherForecast] = []
    sufficient_districts = 0
    insufficient_districts = 0

    for item in district_samples:
        start_idx, end_idx = item["slice"]
        pts = item["points"]
        district_point_results = point_results[start_idx:end_idx]
        sample_coords_meta = [{"lat": lat, "lon": lon} for lat, lon in pts]
        if len(pts) < MIN_VALID_SAMPLES or not district_point_results:
            insufficient_districts += 1
            continue

        # Align by valid_at timestamp across all interior grid points in the district
        by_time: dict = {}
        for pt_res in district_point_results:
            for rec in pt_res["records"]:
                by_time.setdefault(rec["valid_at"], []).append(rec)

        district_has_valid_future = False
        for valid_at, recs in sorted(by_time.items()):
            for indicator_code, unit in DISTRICT_INDICATORS.items():
                if indicator_code in OPTIONAL_DISTRICT_INDICATORS and not any(
                    indicator_code in rec["values"] for rec in recs
                ):
                    continue
                values = [
                    rec["values"].get(indicator_code)
                    for rec in recs
                    if rec["values"].get(indicator_code) is not None
                ]
                valid_count = len(values)
                if valid_count >= MIN_VALID_SAMPLES:
                    mean_val = _aggregate_district_indicator(indicator_code, values)
                    quality = "VALID" if valid_at > retrieved_at else "STALE"
                    if quality == "VALID":
                        district_has_valid_future = True
                else:
                    mean_val = None
                    quality = "MISSING"

                rows_to_create.append(
                    DistrictWeatherForecast(
                        district_id=item["district_id"],
                        district_name=item["district_name"],
                        source=source,
                        indicator_code=indicator_code,
                        value=mean_val,
                        unit=unit,
                        valid_at=valid_at,
                        retrieved_at=retrieved_at,
                        sample_point_count=len(pts),
                        valid_sample_count=valid_count,
                        spatial_method=SPATIAL_METHOD,
                        sample_coordinates=sample_coords_meta,
                        source_record_id=(
                            f"{item['district_id']}:{indicator_code}:{valid_at.isoformat()}"
                        ),
                        quality_status=quality,
                        transformation_notes=(
                            f"Spatial arithmetic mean across {valid_count}/{len(pts)} "
                            f"interior grid sample points inside the {item['district_name']} "
                            f"ADM2 polygon ({SPATIAL_METHOD}); minimum sufficiency "
                            f"{MIN_VALID_SAMPLES} points."
                        ),
                    )
                )
        if district_has_valid_future:
            sufficient_districts += 1
        else:
            insufficient_districts += 1

    with transaction.atomic():
        for row in rows_to_create:
            row.full_clean()
        DistrictWeatherForecast.objects.bulk_create(rows_to_create, batch_size=500)

    return {
        "source": source.source_name,
        "retrieved_at": retrieved_at.isoformat(),
        "spatial_method": SPATIAL_METHOD,
        "min_valid_samples": MIN_VALID_SAMPLES,
        "districts_processed": len(district_samples),
        "sufficient_districts": sufficient_districts,
        "insufficient_districts": insufficient_districts,
        "records_created": len(rows_to_create),
    }
