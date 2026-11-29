import io
import json
import logging
import math
import time
from datetime import datetime, timezone as dt_timezone
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.core.cache import cache

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None

LOGGER = logging.getLogger(__name__)
RAINVIEWER_API_URL = "https://api.rainviewer.com/public/weather-maps.json"
RAINVIEWER_ATTRIBUTION = {
    "label": "Weather data by RainViewer",
    "url": "https://www.rainviewer.com/",
}
RAINVIEWER_CACHE_KEY = "heatshield:rainviewer:weather-maps:v1"
RAINVIEWER_CACHE_TTL_SECONDS = 180
RAINVIEWER_MAX_ZOOM = 7
RAINVIEWER_COLOR_SCHEME = 2  # Universal Blue (public API supported scheme)
RAINVIEWER_OPTIONS = "1_1"  # smooth=1, snow=1
MAX_METADATA_BYTES = 1_000_000
MAX_TILE_BYTES = 512_000

# Uttar Pradesh approximate bounding box (lat 23.8..30.5, lon 77.0..84.7) at z=6 -> x in [45..47], y in [26..27]
UP_CHECK_ZOOM = 6
UP_CHECK_BBOX_COORDS = (
    (29.8, 77.7),  # NW UP (Saharanpur / Meerut)
    (28.5, 81.0),  # N-Central UP (Bareilly / Lakhimpur)
    (26.8, 83.4),  # NE UP (Gorakhpur)
    (25.4, 78.6),  # SW UP (Jhansi)
    (26.4, 80.3),  # Central UP (Kanpur / Lucknow)
    (25.3, 83.0),  # SE UP (Varanasi / Sonbhadra)
)


class RainViewerError(RuntimeError):
    def __init__(self, message: str, *, code: str = "RAINVIEWER_UNAVAILABLE"):
        super().__init__(message)
        self.code = code


def _tile_xy(lat: float, lon: float, zoom: int) -> tuple[int, int]:
    n = 2 ** zoom
    x = int((lon + 180.0) / 360.0 * n)
    lat_rad = math.radians(lat)
    y = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return x, y


def _tile_has_nonzero_pixels(raw_png: bytes) -> bool:
    if Image is not None:
        try:
            with Image.open(io.BytesIO(raw_png)) as im:
                rgba = im.convert("RGBA")
                return any(pixel[3] > 0 for pixel in rgba.getdata())
        except Exception:
            return len(raw_png) > 400
    # Empty RainViewer transparent 256x256 PNGs are ~334 bytes; radar echoes are larger.
    return len(raw_png) > 400


def _fetch_json_with_retries(
    url: str,
    *,
    timeout: float,
    max_attempts: int,
    opener: Callable[..., Any],
    sleep: Callable[[float], None],
) -> dict[str, Any]:
    request = Request(
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": "HeatShield-AI/1.0",
        },
    )
    for attempt in range(1, max_attempts + 1):
        try:
            with opener(request, timeout=timeout) as response:
                body = response.read(MAX_METADATA_BYTES + 1)
            if len(body) > MAX_METADATA_BYTES:
                raise RainViewerError(
                    "RainViewer metadata exceeded size limit.",
                    code="RAINVIEWER_RESPONSE_TOO_LARGE",
                )
            payload = json.loads(body)
            if not isinstance(payload, dict):
                raise RainViewerError("RainViewer metadata payload must be a JSON object.")
            return payload
        except HTTPError as error:
            retryable = error.code == 429 or 500 <= error.code < 600
            if not retryable or attempt == max_attempts:
                raise RainViewerError(
                    f"RainViewer API returned HTTP {error.code}.",
                    code="RAINVIEWER_HTTP_ERROR",
                ) from error
        except (URLError, TimeoutError) as error:
            if attempt == max_attempts:
                raise RainViewerError(
                    "RainViewer API request failed after bounded retries.",
                    code="RAINVIEWER_NETWORK_ERROR",
                ) from error
        except json.JSONDecodeError as error:
            raise RainViewerError(
                "RainViewer API returned invalid JSON.",
                code="RAINVIEWER_INVALID_JSON",
            ) from error
        if attempt < max_attempts:
            sleep(min(0.25 * (2 ** (attempt - 1)), 1.5))
    raise RainViewerError("RainViewer request failed.")


def verify_up_radar_coverage(
    host: str,
    latest_path: str,
    *,
    timeout: float = 8.0,
    opener: Callable[..., Any] = urlopen,
) -> dict[str, Any]:
    """Probe the 256px RainViewer tiles covering Uttar Pradesh at z=6 for real PNG availability."""
    tile_coords = sorted({_tile_xy(lat, lon, UP_CHECK_ZOOM) for lat, lon in UP_CHECK_BBOX_COORDS})
    tiles_ok = 0
    tiles_with_echoes = 0
    total_nonzero_tiles_checked = len(tile_coords)
    sample_tile_urls: list[str] = []

    for x, y in tile_coords:
        tile_url = (
            f"{host}{latest_path}/256/{UP_CHECK_ZOOM}/{x}/{y}/"
            f"{RAINVIEWER_COLOR_SCHEME}/{RAINVIEWER_OPTIONS}.png"
        )
        request = Request(tile_url, headers={"User-Agent": "HeatShield-AI/1.0"})
        try:
            with opener(request, timeout=timeout) as response:
                status = getattr(response, "status", 200)
                body = response.read(MAX_TILE_BYTES + 1)
            if status == 200 and len(body) <= MAX_TILE_BYTES and body.startswith(b"\x89PNG"):
                tiles_ok += 1
                sample_tile_urls.append(tile_url)
                if _tile_has_nonzero_pixels(body):
                    tiles_with_echoes += 1
        except Exception as exc:
            LOGGER.debug("RainViewer tile probe failed for (%s,%s): %s", x, y, exc)

    if tiles_ok == 0:
        coverage_status = "UNAVAILABLE"
        note = (
            "RainViewer radar tiles could not be verified for Uttar Pradesh "
            "(upstream tile endpoints did not return valid PNG tiles)."
        )
    elif tiles_with_echoes > 0:
        coverage_status = "ECHOES_DETECTED"
        note = (
            f"Verified {tiles_ok}/{total_nonzero_tiles_checked} Uttar Pradesh radar tiles at zoom {UP_CHECK_ZOOM}; "
            f"{tiles_with_echoes} tile(s) contain active precipitation echoes for this frame."
        )
    else:
        coverage_status = "CLEAR_OR_LIMITED_COVERAGE"
        note = (
            f"Verified {tiles_ok}/{total_nonzero_tiles_checked} Uttar Pradesh radar tiles at zoom {UP_CHECK_ZOOM} "
            "(all valid PNGs): zero precipitation echoes currently detected across sampled UP tiles, indicating "
            "clear sky conditions or sparse ground Doppler radar coverage in public composite feeds."
        )

    return {
        "zoom_checked": UP_CHECK_ZOOM,
        "tiles_checked": total_nonzero_tiles_checked,
        "tiles_ok": tiles_ok,
        "tiles_with_echoes": tiles_with_echoes,
        "coverage_status": coverage_status,
        "note": note,
        "verified_sample_tile_urls": sample_tile_urls[:3],
    }


def get_rainviewer_radar_payload(
    *,
    force_refresh: bool = False,
    timeout: float = 12.0,
    max_attempts: int = 3,
    opener: Callable[..., Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """Fetch cached RainViewer weather radar frame metadata and verify UP coverage."""
    if not force_refresh and opener is None:
        cached = cache.get(RAINVIEWER_CACHE_KEY)
        if cached is not None:
            return cached

    active_opener = opener or urlopen
    fetched_at = datetime.now(dt_timezone.utc)
    try:
        raw = _fetch_json_with_retries(
            RAINVIEWER_API_URL,
            timeout=timeout,
            max_attempts=max_attempts,
            opener=active_opener,
            sleep=sleep,
        )
    except RainViewerError as error:
        return {
            "status": "unavailable",
            "source": "RainViewer Weather Maps API",
            "api_url": RAINVIEWER_API_URL,
            "is_precipitation_radar": True,
            "is_heat_risk_radar": False,
            "nowcast_available": False,
            "nowcast_note": "Future nowcast frames are discontinued on the RainViewer public API.",
            "max_zoom": RAINVIEWER_MAX_ZOOM,
            "color_scheme": RAINVIEWER_COLOR_SCHEME,
            "options": RAINVIEWER_OPTIONS,
            "host": None,
            "generated_at": None,
            "retrieved_at": fetched_at.isoformat(),
            "frames": [],
            "up_coverage": {
                "zoom_checked": UP_CHECK_ZOOM,
                "tiles_checked": 0,
                "tiles_ok": 0,
                "tiles_with_echoes": 0,
                "coverage_status": "UNAVAILABLE",
                "note": str(error),
                "verified_sample_tile_urls": [],
            },
            "error": str(error),
            "attribution": RAINVIEWER_ATTRIBUTION,
        }

    host = str(raw.get("host") or "").strip().rstrip("/")
    if not host.startswith("https://"):
        host = ""

    raw_past = ((raw.get("radar") or {}).get("past") or [])
    frames: list[dict[str, Any]] = []
    for entry in raw_past:
        if not isinstance(entry, dict):
            continue
        ts = entry.get("time")
        path = str(entry.get("path") or "").strip()
        if not isinstance(ts, (int, float)) or not path.startswith("/"):
            continue
        ts_int = int(ts)
        frame_dt = datetime.fromtimestamp(ts_int, tz=dt_timezone.utc)
        tile_template = (
            f"{host}{path}/256/{{z}}/{{x}}/{{y}}/{RAINVIEWER_COLOR_SCHEME}/{RAINVIEWER_OPTIONS}.png"
            if host
            else None
        )
        frames.append(
            {
                "time": ts_int,
                "timestamp": frame_dt.isoformat(),
                "path": path,
                "tile_url_template": tile_template,
            }
        )

    generated_raw = raw.get("generated")
    generated_at = (
        datetime.fromtimestamp(int(generated_raw), tz=dt_timezone.utc).isoformat()
        if isinstance(generated_raw, (int, float))
        else None
    )

    if not frames or not host:
        payload = {
            "status": "unavailable",
            "source": "RainViewer Weather Maps API",
            "api_url": RAINVIEWER_API_URL,
            "is_precipitation_radar": True,
            "is_heat_risk_radar": False,
            "nowcast_available": False,
            "nowcast_note": "Future nowcast frames are discontinued on the RainViewer public API.",
            "max_zoom": RAINVIEWER_MAX_ZOOM,
            "color_scheme": RAINVIEWER_COLOR_SCHEME,
            "options": RAINVIEWER_OPTIONS,
            "host": host or None,
            "generated_at": generated_at,
            "retrieved_at": fetched_at.isoformat(),
            "frames": [],
            "up_coverage": {
                "zoom_checked": UP_CHECK_ZOOM,
                "tiles_checked": 0,
                "tiles_ok": 0,
                "tiles_with_echoes": 0,
                "coverage_status": "UNAVAILABLE",
                "note": "RainViewer returned no past radar frames.",
                "verified_sample_tile_urls": [],
            },
            "error": "No RainViewer precipitation radar frames were returned.",
            "attribution": RAINVIEWER_ATTRIBUTION,
        }
        return payload

    up_coverage = verify_up_radar_coverage(
        host,
        frames[-1]["path"],
        timeout=min(timeout, 8.0),
        opener=active_opener,
    )
    payload = {
        "status": "available" if up_coverage["tiles_ok"] > 0 else "unavailable",
        "source": "RainViewer Weather Maps API",
        "api_url": RAINVIEWER_API_URL,
        "is_precipitation_radar": True,
        "is_heat_risk_radar": False,
        "nowcast_available": False,
        "nowcast_note": "Past observed radar frames only; public API nowcast predictions were discontinued.",
        "max_zoom": RAINVIEWER_MAX_ZOOM,
        "color_scheme": RAINVIEWER_COLOR_SCHEME,
        "color_scheme_name": "Universal Blue",
        "options": RAINVIEWER_OPTIONS,
        "host": host,
        "generated_at": generated_at,
        "retrieved_at": fetched_at.isoformat(),
        "frames": frames,
        "up_coverage": up_coverage,
        "error": None if up_coverage["tiles_ok"] > 0 else up_coverage["note"],
        "attribution": RAINVIEWER_ATTRIBUTION,
    }
    if opener is None:
        cache.set(RAINVIEWER_CACHE_KEY, payload, timeout=RAINVIEWER_CACHE_TTL_SECONDS)
    return payload
