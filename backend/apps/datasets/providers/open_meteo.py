import json
import logging
import math
import socket
import time
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


LOGGER = logging.getLogger(__name__)
ARCHIVE_ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_ENDPOINT = "https://api.open-meteo.com/v1/forecast"
HISTORICAL_FORECAST_ENDPOINT = "https://historical-forecast-api.open-meteo.com/v1/forecast"
MAX_RESPONSE_BYTES = 8_000_000
HISTORICAL_VARIABLES = {
    "temperature_2m_mean": ("AIR_TEMPERATURE", "degree_celsius", "required"),
    "relative_humidity_2m_mean": ("RELATIVE_HUMIDITY", "percent", "required"),
    "wind_speed_10m_mean": ("WIND_SPEED", "kilometer_per_hour", "optional"),
}
FORECAST_VARIABLES = {
    "temperature_2m": ("AIR_TEMPERATURE", "degree_celsius", "required"),
    "relative_humidity_2m": ("RELATIVE_HUMIDITY", "percent", "required"),
    "apparent_temperature": ("APPARENT_TEMPERATURE", "degree_celsius", "optional"),
    "wind_speed_10m": ("WIND_SPEED", "kilometer_per_hour", "required"),
    "wind_direction_10m": ("WIND_DIRECTION", "degree", "optional"),
    "precipitation": ("PRECIPITATION", "millimeter", "optional"),
    "weather_code": ("WEATHER_CODE", "wmo_code", "optional"),
}


class OpenMeteoError(ValueError):
    def __init__(self, message: str, *, code: str = "OPEN_METEO_INVALID_RESPONSE"):
        super().__init__(message)
        self.code = code


class OpenMeteoProvider:
    def __init__(
        self,
        *,
        timeout: float = 20,
        max_attempts: int = 3,
        opener: Callable[..., Any] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        if timeout <= 0 or not math.isfinite(timeout):
            raise ValueError("Open-Meteo timeout must be a positive finite number.")
        if max_attempts < 1 or max_attempts > 5:
            raise ValueError("Open-Meteo max_attempts must be between 1 and 5.")
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.opener = opener or urlopen
        self.sleep = sleep

    @staticmethod
    def _coordinates(latitude: Any, longitude: Any) -> tuple[Decimal, Decimal]:
        try:
            lat = Decimal(str(latitude))
            lon = Decimal(str(longitude))
        except (InvalidOperation, ValueError) as error:
            raise OpenMeteoError(
                "Latitude and longitude must be numeric.",
                code="OPEN_METEO_INVALID_COORDINATES",
            ) from error
        if (
            not lat.is_finite()
            or not lon.is_finite()
            or not Decimal("-90") <= lat <= Decimal("90")
            or not Decimal("-180") <= lon <= Decimal("180")
        ):
            raise OpenMeteoError(
                "Latitude or longitude is outside its valid range.",
                code="OPEN_METEO_INVALID_COORDINATES",
            )
        return lat, lon

    def _get_json(
        self,
        endpoint: str,
        params: dict[str, str],
    ) -> tuple[dict[str, Any], bytes, str, int]:
        url = f"{endpoint}?{urlencode(params)}"
        request = Request(url, headers={"Accept": "application/json"})
        for attempt in range(1, self.max_attempts + 1):
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise OpenMeteoError(
                        "Open-Meteo response exceeded the size limit.",
                        code="OPEN_METEO_RESPONSE_TOO_LARGE",
                    )
                payload = json.loads(body)
                if not isinstance(payload, dict):
                    raise OpenMeteoError(
                        "Open-Meteo response must be a JSON object."
                    )
                return payload, body, url, attempt
            except HTTPError as error:
                retryable = error.code == 429 or 500 <= error.code < 600
                if not retryable or attempt == self.max_attempts:
                    LOGGER.error("Open-Meteo returned HTTP %s.", error.code)
                    raise OpenMeteoError(
                        f"Open-Meteo request failed with HTTP {error.code}.",
                        code="OPEN_METEO_HTTP_ERROR",
                    ) from error
                LOGGER.warning(
                    "Open-Meteo returned retryable HTTP %s; retry %s of %s.",
                    error.code,
                    attempt,
                    self.max_attempts - 1,
                )
            except (URLError, TimeoutError, socket.timeout) as error:
                if attempt == self.max_attempts:
                    LOGGER.error("Open-Meteo request failed after %s attempts.", attempt)
                    raise OpenMeteoError(
                        "Open-Meteo request failed after bounded retries.",
                        code="OPEN_METEO_NETWORK_ERROR",
                    ) from error
                LOGGER.warning(
                    "Open-Meteo network error; retry %s of %s.",
                    attempt,
                    self.max_attempts - 1,
                )
            except json.JSONDecodeError as error:
                raise OpenMeteoError(
                    "Open-Meteo returned invalid JSON.",
                    code="OPEN_METEO_INVALID_JSON",
                ) from error
            if attempt < self.max_attempts:
                self.sleep(min(0.25 * (2 ** (attempt - 1)), 2))
        raise OpenMeteoError("Open-Meteo request did not complete.")

    @staticmethod
    def _resolved_coordinates(payload: dict[str, Any]) -> tuple[Decimal, Decimal]:
        return OpenMeteoProvider._coordinates(
            payload.get("latitude"),
            payload.get("longitude"),
        )

    @staticmethod
    def _validate_timezone(payload: dict[str, Any], requested: str) -> str:
        returned = payload.get("timezone")
        if not isinstance(returned, str) or returned != requested:
            raise OpenMeteoError(
                "Open-Meteo response timezone does not match the requested timezone.",
                code="OPEN_METEO_INVALID_TIMEZONE",
            )
        try:
            ZoneInfo(returned)
        except ZoneInfoNotFoundError as error:
            raise OpenMeteoError(
                "Open-Meteo returned an unsupported timezone.",
                code="OPEN_METEO_INVALID_TIMEZONE",
            ) from error
        return returned

    @staticmethod
    def _numeric_value(raw_value: Any, indicator_code: str) -> Decimal | None:
        if raw_value is None or raw_value == -999:
            return None
        try:
            value = Decimal(str(raw_value))
        except (InvalidOperation, ValueError) as error:
            raise OpenMeteoError(
                f"Open-Meteo returned a non-numeric {indicator_code} value."
            ) from error
        if not value.is_finite():
            raise OpenMeteoError(
                f"Open-Meteo returned a non-finite {indicator_code} value."
            )
        if indicator_code == "AIR_TEMPERATURE" and not Decimal("-100") <= value <= Decimal("70"):
            raise OpenMeteoError(
                "Open-Meteo air temperature is outside the supported physical range."
            )
        if indicator_code == "APPARENT_TEMPERATURE" and not Decimal("-100") <= value <= Decimal("85"):
            raise OpenMeteoError(
                "Open-Meteo apparent temperature is outside the supported physical range."
            )
        if indicator_code == "RELATIVE_HUMIDITY" and not Decimal("0") <= value <= Decimal("100"):
            raise OpenMeteoError(
                "Open-Meteo relative humidity is outside the [0, 100]% range."
            )
        if indicator_code == "WIND_SPEED" and value < 0:
            raise OpenMeteoError("Open-Meteo wind speed cannot be negative.")
        if indicator_code == "WIND_DIRECTION" and not Decimal("0") <= value <= Decimal("360"):
            raise OpenMeteoError("Open-Meteo wind direction must be in [0, 360] degrees.")
        if indicator_code == "PRECIPITATION" and value < 0:
            raise OpenMeteoError("Open-Meteo precipitation cannot be negative.")
        if indicator_code == "WEATHER_CODE" and not Decimal("0") <= value <= Decimal("99"):
            raise OpenMeteoError("Open-Meteo WMO weather code must be in [0, 99].")
        return value

    def fetch_weather(
        self,
        location: str,
        *,
        scenario_id: str | None = None,
    ) -> dict[str, Any]:
        if scenario_id is not None:
            raise OpenMeteoError(
                "Open-Meteo live weather does not accept illustrative demo scenarios.",
                code="OPEN_METEO_UNSUPPORTED_SCENARIO",
            )
        if not isinstance(location, str):
            raise OpenMeteoError(
                "Open-Meteo location must contain latitude and longitude.",
                code="OPEN_METEO_INVALID_LOCATION",
            )
        parts = [part.strip() for part in location.split(",", 1)]
        if len(parts) != 2:
            raise OpenMeteoError(
                "Open-Meteo location must use the latitude,longitude format.",
                code="OPEN_METEO_INVALID_LOCATION",
            )
        latitude, longitude = parts
        result = self.fetch_forecast_hourly(
            latitude,
            longitude,
            timezone="Asia/Kolkata",
            forecast_days=1,
        )
        tzinfo = ZoneInfo(result["timezone"])
        now = datetime.now(tzinfo)
        eligible_records = [
            record
            for record in result["records"]
            if record["valid_at"] <= now
            and all(value is not None for value in record["values"].values())
        ]
        if not eligible_records:
            raise OpenMeteoError(
                "Open-Meteo returned no complete hourly record for the latest available time.",
                code="OPEN_METEO_NO_CURRENT_RECORD",
            )
        record = eligible_records[-1]
        observations = [
            {
                "indicator_code": code,
                "value": float(value),
                "unit": unit,
                "measurement_period": "latest_available_hour",
                "valid_at": record["valid_at"].isoformat(),
            }
            for code, unit in (
                ("AIR_TEMPERATURE", "degree_celsius"),
                ("RELATIVE_HUMIDITY", "percent"),
            )
            if (value := record["values"].get(code)) is not None
        ]
        if len(observations) != 2:
            raise OpenMeteoError(
                "Open-Meteo returned incomplete current weather inputs.",
                code="OPEN_METEO_NO_CURRENT_RECORD",
            )
        return {
            "source": "Open-Meteo",
            "data_class": "derived",
            "classification": "forecast",
            "location": location,
            "spatial_resolution": result["spatial_resolution"],
            "retrieved_at": datetime.now(tzinfo).isoformat(),
            "valid_at": record["valid_at"].isoformat(),
            "timezone": result["timezone"],
            "scenario_id": None,
            "scenario_name": None,
            "observations": observations,
            "quality_status": "VALID",
            "provider_request": {
                "request_url": result["request_url"],
                "attempts": result["attempts"],
            },
        }

    def fetch_historical_daily(
        self,
        latitude: Any,
        longitude: Any,
        period_start: date,
        period_end: date,
        *,
        timezone: str = "Asia/Kolkata",
    ) -> dict[str, Any]:
        lat, lon = self._coordinates(latitude, longitude)
        if (
            not isinstance(period_start, date)
            or isinstance(period_start, datetime)
            or not isinstance(period_end, date)
            or isinstance(period_end, datetime)
        ):
            raise OpenMeteoError("Historical dates must be date values.")
        if period_end < period_start:
            raise OpenMeteoError("Historical period end precedes its start.")
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as error:
            raise OpenMeteoError("Requested timezone is unsupported.") from error

        payload, body, url, attempts = self._get_json(
            ARCHIVE_ENDPOINT,
            {
                "latitude": str(lat),
                "longitude": str(lon),
                "start_date": period_start.isoformat(),
                "end_date": period_end.isoformat(),
                "daily": ",".join(HISTORICAL_VARIABLES),
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "timezone": timezone,
            },
        )
        daily = payload.get("daily")
        units = payload.get("daily_units")
        if not isinstance(daily, dict) or not isinstance(units, dict):
            raise OpenMeteoError("Open-Meteo response is missing daily data or units.")
        returned_timezone = self._validate_timezone(payload, timezone)
        resolved_latitude, resolved_longitude = self._resolved_coordinates(payload)
        dates = daily.get("time")
        if not isinstance(dates, list) or not dates:
            raise OpenMeteoError("Open-Meteo response contains no daily dates.")
        if units.get("time") != "iso8601":
            raise OpenMeteoError("Open-Meteo returned an unexpected date unit.")
        expected_units = {
            "temperature_2m_mean": "°C",
            "relative_humidity_2m_mean": "%",
            "wind_speed_10m_mean": "km/h",
        }
        for variable, expected_unit in expected_units.items():
            if variable in daily and units.get(variable) != expected_unit:
                unit_label = {
                    "temperature_2m_mean": "temperature",
                    "relative_humidity_2m_mean": "relative humidity",
                    "wind_speed_10m_mean": "wind speed",
                }[variable]
                raise OpenMeteoError(
                    f"Unexpected {unit_label} unit from Open-Meteo."
                )

        parsed_dates: list[date] = []
        for date_text in dates:
            try:
                parsed_date = date.fromisoformat(date_text)
            except (TypeError, ValueError) as error:
                raise OpenMeteoError(
                    "Open-Meteo returned an invalid historical date."
                ) from error
            if not period_start <= parsed_date <= period_end:
                raise OpenMeteoError(
                    "Open-Meteo returned a date outside the requested period."
                )
            parsed_dates.append(parsed_date)
        if parsed_dates != sorted(set(parsed_dates)):
            raise OpenMeteoError("Open-Meteo daily dates are duplicated or unordered.")
        expected_dates = set()
        current_date = period_start
        while current_date <= period_end:
            expected_dates.add(current_date)
            current_date += timedelta(days=1)
        missing_dates = sorted(expected_dates - set(parsed_dates))

        for variable, (_code, _unit, required) in HISTORICAL_VARIABLES.items():
            values = daily.get(variable)
            if variable not in daily and required == "optional":
                continue
            if not isinstance(values, list) or len(values) != len(parsed_dates):
                raise OpenMeteoError(
                    f"Open-Meteo response is missing aligned values for {variable}."
                )

        records = []
        for index, observed_date in enumerate(parsed_dates):
            values: dict[str, Decimal | None] = {}
            for variable, (code, _unit, required) in HISTORICAL_VARIABLES.items():
                series = daily.get(variable)
                if series is None and required == "optional":
                    continue
                values[code] = self._numeric_value(series[index], code)
            records.append(
                {
                    "date": observed_date,
                    "source_record_id": observed_date.isoformat(),
                    "values": values,
                }
            )

        return {
            "source": "Open-Meteo",
            "endpoint": ARCHIVE_ENDPOINT,
            "request_url": url,
            "requested_coordinates": {"latitude": lat, "longitude": lon},
            "resolved_coordinates": {
                "latitude": resolved_latitude,
                "longitude": resolved_longitude,
            },
            "timezone": returned_timezone,
            "utc_offset_seconds": payload.get("utc_offset_seconds"),
            "spatial_resolution": (
                "Provider-resolved model grid point; exact grid resolution "
                "is not included in the response."
            ),
            "units": {
                code: unit for _variable, (code, unit, _required) in HISTORICAL_VARIABLES.items()
            },
            "records": records,
            "missing_dates": missing_dates,
            "response_body": body,
            "attempts": attempts,
        }

    def fetch_forecast_hourly(
        self,
        latitude: Any,
        longitude: Any,
        *,
        timezone: str = "Asia/Kolkata",
        forecast_days: int = 7,
    ) -> dict[str, Any]:
        lat, lon = self._coordinates(latitude, longitude)
        if not isinstance(forecast_days, int) or isinstance(forecast_days, bool) or not 1 <= forecast_days <= 16:
            raise OpenMeteoError(
                "Forecast days must be an integer from 1 to 16.",
                code="OPEN_METEO_INVALID_FORECAST_RANGE",
            )
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as error:
            raise OpenMeteoError("Requested timezone is unsupported.") from error

        payload, body, url, attempts = self._get_json(
            FORECAST_ENDPOINT,
            {
                "latitude": str(lat),
                "longitude": str(lon),
                "hourly": ",".join(FORECAST_VARIABLES),
                "forecast_days": str(forecast_days),
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "timezone": timezone,
            },
        )
        parsed = self._parse_hourly_payload(payload, timezone)
        return {
            **parsed,
            "endpoint": FORECAST_ENDPOINT,
            "request_url": url,
            "requested_coordinates": {"latitude": lat, "longitude": lon},
            "response_body": body,
            "attempts": attempts,
        }

    def _fetch_dated_hourly(
        self,
        endpoint: str,
        latitude: Any,
        longitude: Any,
        period_start: date,
        period_end: date,
        *,
        timezone: str = "Asia/Kolkata",
        classification: str,
    ) -> dict[str, Any]:
        lat, lon = self._coordinates(latitude, longitude)
        if (
            not isinstance(period_start, date)
            or isinstance(period_start, datetime)
            or not isinstance(period_end, date)
            or isinstance(period_end, datetime)
        ):
            raise OpenMeteoError("Historical dates must be date values.")
        if period_end < period_start:
            raise OpenMeteoError("Historical period end precedes its start.")
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as error:
            raise OpenMeteoError("Requested timezone is unsupported.") from error

        payload, body, url, attempts = self._get_json(
            endpoint,
            {
                "latitude": str(lat),
                "longitude": str(lon),
                "start_date": period_start.isoformat(),
                "end_date": period_end.isoformat(),
                "hourly": ",".join(FORECAST_VARIABLES),
                "temperature_unit": "celsius",
                "wind_speed_unit": "kmh",
                "timezone": timezone,
            },
        )
        parsed = self._parse_hourly_payload(payload, timezone)
        return {
            **parsed,
            "classification": classification,
            "endpoint": endpoint,
            "request_url": url,
            "requested_coordinates": {"latitude": lat, "longitude": lon},
            "response_body": body,
            "attempts": attempts,
        }

    def fetch_historical_hourly(
        self,
        latitude: Any,
        longitude: Any,
        period_start: date,
        period_end: date,
        *,
        timezone: str = "Asia/Kolkata",
    ) -> dict[str, Any]:
        """Fetch hourly reanalysis weather from Open-Meteo Historical Archive API."""
        return self._fetch_dated_hourly(
            ARCHIVE_ENDPOINT,
            latitude,
            longitude,
            period_start,
            period_end,
            timezone=timezone,
            classification="historical_reanalysis",
        )

    def fetch_historical_forecast_hourly(
        self,
        latitude: Any,
        longitude: Any,
        period_start: date,
        period_end: date,
        *,
        timezone: str = "Asia/Kolkata",
    ) -> dict[str, Any]:
        """Fetch archived hourly forecast runs from Open-Meteo Historical Forecast API."""
        return self._fetch_dated_hourly(
            HISTORICAL_FORECAST_ENDPOINT,
            latitude,
            longitude,
            period_start,
            period_end,
            timezone=timezone,
            classification="historical_forecast",
        )

    def _parse_hourly_payload(
        self,
        payload: dict[str, Any],
        timezone: str,
    ) -> dict[str, Any]:
        hourly = payload.get("hourly")
        units = payload.get("hourly_units")
        if not isinstance(hourly, dict) or not isinstance(units, dict):
            raise OpenMeteoError("Open-Meteo response is missing hourly data or units.")
        returned_timezone = self._validate_timezone(payload, timezone)
        resolved_latitude, resolved_longitude = self._resolved_coordinates(payload)
        times = hourly.get("time")
        if not isinstance(times, list) or not times:
            raise OpenMeteoError("Open-Meteo response contains no forecast times.")

        expected_units = {
            "temperature_2m": "°C",
            "relative_humidity_2m": "%",
            "apparent_temperature": "°C",
            "wind_speed_10m": "km/h",
            "wind_direction_10m": "°",
            "precipitation": "mm",
            "weather_code": "wmo code",
        }
        present_variables: list[tuple[str, str]] = []
        for variable, (code, _unit, required) in FORECAST_VARIABLES.items():
            if variable not in hourly:
                if required == "optional":
                    continue
                raise OpenMeteoError(
                    f"Open-Meteo response is missing aligned values for {variable}."
                )
            if units.get(variable) != expected_units[variable]:
                raise OpenMeteoError(
                    f"Open-Meteo returned an unexpected unit for {variable}."
                )
            values = hourly.get(variable)
            if not isinstance(values, list) or len(values) != len(times):
                raise OpenMeteoError(
                    f"Open-Meteo response is missing aligned values for {variable}."
                )
            present_variables.append((variable, code))

        try:
            tzinfo = ZoneInfo(returned_timezone)
        except ZoneInfoNotFoundError as error:
            raise OpenMeteoError("Open-Meteo returned an unsupported timezone.") from error
        valid_times: list[datetime] = []
        for time_text in times:
            try:
                valid_at = datetime.fromisoformat(time_text)
            except (TypeError, ValueError) as error:
                raise OpenMeteoError(
                    "Open-Meteo returned an invalid forecast timestamp."
                ) from error
            if valid_at.tzinfo is None:
                valid_at = valid_at.replace(tzinfo=tzinfo)
            valid_times.append(valid_at)
        if valid_times != sorted(set(valid_times)):
            raise OpenMeteoError(
                "Open-Meteo forecast timestamps are duplicated or unordered."
            )

        records = []
        for index, valid_at in enumerate(valid_times):
            values = {
                code: self._numeric_value(hourly[variable][index], code)
                for variable, code in present_variables
            }
            records.append(
                {
                    "valid_at": valid_at,
                    "source_record_id": valid_at.isoformat(),
                    "values": values,
                    "quality_status": (
                        "VALID" if all(value is not None for value in values.values()) else "MISSING"
                    ),
                }
            )

        present_codes = {code for _var, code in present_variables}
        return {
            "source": "Open-Meteo",
            "resolved_coordinates": {
                "latitude": resolved_latitude,
                "longitude": resolved_longitude,
            },
            "timezone": returned_timezone,
            "utc_offset_seconds": payload.get("utc_offset_seconds"),
            "spatial_resolution": (
                "Provider-resolved forecast model grid point; exact grid "
                "resolution is not included in the response."
            ),
            "units": {
                code: unit
                for _variable, (code, unit, _req) in FORECAST_VARIABLES.items()
                if code in present_codes
            },
            "records": records,
        }

    def fetch_forecast_hourly_batch(
        self,
        coordinates: list[tuple[Any, Any]],
        *,
        timezone: str = "Asia/Kolkata",
        forecast_days: int = 2,
    ) -> list[dict[str, Any]]:
        """Fetch hourly forecasts for multiple coordinates in a single Open-Meteo batch call."""
        if not coordinates:
            return []
        if not isinstance(forecast_days, int) or isinstance(forecast_days, bool) or not 1 <= forecast_days <= 16:
            raise OpenMeteoError(
                "Forecast days must be an integer from 1 to 16.",
                code="OPEN_METEO_INVALID_FORECAST_RANGE",
            )
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError as error:
            raise OpenMeteoError("Requested timezone is unsupported.") from error

        validated = [self._coordinates(lat, lon) for lat, lon in coordinates]
        params = {
            "latitude": ",".join(str(lat) for lat, _lon in validated),
            "longitude": ",".join(str(lon) for _lat, lon in validated),
            "hourly": ",".join(FORECAST_VARIABLES),
            "forecast_days": str(forecast_days),
            "temperature_unit": "celsius",
            "wind_speed_unit": "kmh",
            "timezone": timezone,
        }
        url = f"{FORECAST_ENDPOINT}?{urlencode(params)}"
        request = Request(url, headers={"Accept": "application/json"})
        payload: Any = None
        body = b""
        attempts = 0
        for attempt in range(1, self.max_attempts + 1):
            attempts = attempt
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise OpenMeteoError(
                        "Open-Meteo response exceeded the size limit.",
                        code="OPEN_METEO_RESPONSE_TOO_LARGE",
                    )
                payload = json.loads(body)
                break
            except HTTPError as error:
                retryable = error.code == 429 or 500 <= error.code < 600
                if not retryable or attempt == self.max_attempts:
                    raise OpenMeteoError(
                        f"Open-Meteo batch request failed with HTTP {error.code}.",
                        code="OPEN_METEO_HTTP_ERROR",
                    ) from error
            except (URLError, TimeoutError, socket.timeout) as error:
                if attempt == self.max_attempts:
                    raise OpenMeteoError(
                        "Open-Meteo batch request failed after bounded retries.",
                        code="OPEN_METEO_NETWORK_ERROR",
                    ) from error
            except json.JSONDecodeError as error:
                raise OpenMeteoError(
                    "Open-Meteo batch response returned invalid JSON.",
                    code="OPEN_METEO_INVALID_JSON",
                ) from error
            if attempt < self.max_attempts:
                self.sleep(min(0.25 * (2 ** (attempt - 1)), 2))

        if len(validated) == 1 and isinstance(payload, dict):
            items = [payload]
        elif isinstance(payload, list) and len(payload) == len(validated):
            items = payload
        else:
            raise OpenMeteoError(
                "Open-Meteo batch response count did not match requested coordinates."
            )

        results = []
        for (lat, lon), item in zip(validated, items):
            if not isinstance(item, dict):
                raise OpenMeteoError("Open-Meteo batch item must be a JSON object.")
            parsed = self._parse_hourly_payload(item, timezone)
            results.append({
                **parsed,
                "endpoint": FORECAST_ENDPOINT,
                "request_url": url,
                "requested_coordinates": {"latitude": lat, "longitude": lon},
                "response_body": body,
                "attempts": attempts,
            })
        return results
