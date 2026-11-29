import json
import logging
import socket
import time
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

LOGGER = logging.getLogger(__name__)
WORLDPOP_BASE_URL = "https://api.worldpop.org/v3"
WORLDPOP_AGESEX_ENDPOINT = f"{WORLDPOP_BASE_URL}/agesex"
MAX_RESPONSE_BYTES = 4_000_000

CHILDREN_BAND_CODES = ("00", "01", "05", "10")
WORKING_BAND_CODES = ("15", "20", "25", "30", "35", "40", "45", "50", "55")
ELDERLY_BAND_CODES = ("60", "65", "70", "75", "80", "85", "90")
ALL_AGE_BAND_CODES = CHILDREN_BAND_CODES + WORKING_BAND_CODES + ELDERLY_BAND_CODES


class WorldPopError(ValueError):
    def __init__(self, message: str, *, code: str = "WORLDPOP_API_ERROR"):
        super().__init__(message)
        self.code = code


def _to_decimal(value: Any, *, field_name: str) -> Decimal:
    if value is None:
        raise WorldPopError(f"WorldPop response missing {field_name}.")
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise WorldPopError(f"WorldPop returned non-numeric {field_name}.") from error
    if not dec.is_finite() or dec < 0:
        raise WorldPopError(f"WorldPop returned invalid {field_name}.")
    return dec


def _sum_band_group(bands: dict[str, Any], codes: tuple[str, ...]) -> Decimal:
    total = Decimal("0")
    for code in codes:
        for prefix in ("f_", "m_"):
            key = f"{prefix}{code}"
            if key not in bands:
                raise WorldPopError(f"WorldPop response missing age-sex band {key}.")
            total += _to_decimal(bands[key], field_name=f"bands.{key}")
    return total


class WorldPopClient:
    """Client for WorldPop v3 polygon demographic & age-sex aggregation API."""

    def __init__(
        self,
        *,
        timeout: float = 30.0,
        max_attempts: int = 3,
        opener: Callable[..., Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.opener = opener or urlopen
        self.sleep = sleep

    def fetch_polygon_agesex(
        self,
        geometry: dict[str, Any],
        *,
        year: int = 2025,
    ) -> dict[str, Any]:
        """Query POST /v3/agesex for a district GeoJSON geometry and aggregate age vulnerability bands."""
        if not isinstance(geometry, dict) or geometry.get("type") not in {"Polygon", "MultiPolygon"}:
            raise WorldPopError(
                "Geometry must be a valid GeoJSON Polygon or MultiPolygon.",
                code="WORLDPOP_INVALID_GEOMETRY",
            )
        if not isinstance(year, int) or isinstance(year, bool) or not 2015 <= year <= 2030:
            raise WorldPopError(
                "WorldPop year must be an integer between 2015 and 2030.",
                code="WORLDPOP_INVALID_YEAR",
            )

        body_bytes = json.dumps({"geojson": geometry, "year": year}).encode("utf-8")
        request = Request(
            WORLDPOP_AGESEX_ENDPOINT,
            data=body_bytes,
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": "HeatShield-AI/1.0",
            },
            method="POST",
        )

        payload: dict[str, Any] | None = None
        attempts = 0
        for attempt in range(1, self.max_attempts + 1):
            attempts = attempt
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    raw = response.read(MAX_RESPONSE_BYTES + 1)
                if len(raw) > MAX_RESPONSE_BYTES:
                    raise WorldPopError(
                        "WorldPop response exceeded maximum size.",
                        code="WORLDPOP_RESPONSE_TOO_LARGE",
                    )
                decoded = json.loads(raw)
                if not isinstance(decoded, dict):
                    raise WorldPopError("WorldPop response must be a JSON object.")
                payload = decoded
                break
            except HTTPError as error:
                retryable = error.code == 429 or 500 <= error.code < 600
                if not retryable or attempt == self.max_attempts:
                    raise WorldPopError(
                        f"WorldPop request failed with HTTP {error.code}.",
                        code="WORLDPOP_HTTP_ERROR",
                    ) from error
                LOGGER.warning("WorldPop HTTP %s; retry %s/%s", error.code, attempt, self.max_attempts - 1)
            except (URLError, TimeoutError, socket.timeout) as error:
                if attempt == self.max_attempts:
                    raise WorldPopError(
                        "WorldPop request failed after bounded retries.",
                        code="WORLDPOP_NETWORK_ERROR",
                    ) from error
                LOGGER.warning("WorldPop network error; retry %s/%s", attempt, self.max_attempts - 1)
            except json.JSONDecodeError as error:
                raise WorldPopError(
                    "WorldPop returned invalid JSON.",
                    code="WORLDPOP_INVALID_JSON",
                ) from error
            if attempt < self.max_attempts:
                self.sleep(min(0.5 * (2 ** (attempt - 1)), 4.0))

        assert payload is not None
        returned_year = payload.get("data_year")
        if returned_year != year:
            raise WorldPopError(
                f"WorldPop returned unexpected year {returned_year!r} instead of {year}.",
                code="WORLDPOP_YEAR_MISMATCH",
            )

        total_pop = _to_decimal(
            payload.get("total_population_all", payload.get("total_population")),
            field_name="total_population_all",
        )
        area_km2 = _to_decimal(payload.get("area_km2"), field_name="area_km2")
        density = _to_decimal(
            payload.get("population_density"), field_name="population_density"
        )
        agesex_coverage = _to_decimal(
            payload.get("agesex_coverage", "1.0"), field_name="agesex_coverage"
        )
        bands = payload.get("bands")
        if not isinstance(bands, dict):
            raise WorldPopError("WorldPop response missing age-sex bands.")

        under_1 = _sum_band_group(bands, ("00",))
        age_1_4 = _sum_band_group(bands, ("01",))
        age_5_9 = _sum_band_group(bands, ("05",))
        age_10_14 = _sum_band_group(bands, ("10",))
        children = under_1 + age_1_4 + age_5_9 + age_10_14
        working_age = _sum_band_group(bands, WORKING_BAND_CODES)
        elderly = _sum_band_group(bands, ELDERLY_BAND_CODES)

        age_sum = children + working_age + elderly
        age_sum_diff = (age_sum - total_pop).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        denominator = age_sum if age_sum > 0 else total_pop
        if denominator > 0:
            children_pct = (children / denominator * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            working_pct = (working_age / denominator * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            elderly_pct = (elderly / denominator * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            vulnerable_pct = ((children + elderly) / denominator * Decimal("100")).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
        else:
            children_pct = working_pct = elderly_pct = vulnerable_pct = Decimal("0.00")

        return {
            "endpoint": WORLDPOP_AGESEX_ENDPOINT,
            "data_source": str(payload.get("data_source") or "WorldPop Global2 R2025A, 100 m"),
            "data_year": year,
            "attempts": attempts,
            "total_population": total_pop.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "area_km2": area_km2.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
            "population_density": density.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "children_population": children.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "working_age_population": working_age.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "elderly_population": elderly.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
            "children_percentage": children_pct,
            "working_age_percentage": working_pct,
            "elderly_percentage": elderly_pct,
            "vulnerable_percentage": vulnerable_pct,
            "agesex_coverage": agesex_coverage.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
            "age_sum_difference": age_sum_diff,
            "band_breakdown": {
                "under_1": float(under_1.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "age_1_4": float(age_1_4.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "age_5_9": float(age_5_9.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "age_10_14": float(age_10_14.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "age_15_59": float(working_age.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "age_60_plus": float(elderly.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                "processing_time_ms": payload.get("processing_time_ms"),
                "task_id": payload.get("task_id"),
                "raw_data_source": payload.get("data_source"),
            },
        }
