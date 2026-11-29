import json
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO
from unittest import TestCase
from urllib.error import URLError

from apps.datasets.providers.open_meteo import (
    OpenMeteoError,
    OpenMeteoProvider,
)


class OpenMeteoProviderTests(TestCase):
    def setUp(self):
        self.historical_payload = {
            "latitude": 28.998,
            "longitude": 77.718,
            "timezone": "Asia/Kolkata",
            "utc_offset_seconds": 19800,
            "daily_units": {
                "time": "iso8601",
                "temperature_2m_mean": "°C",
                "relative_humidity_2m_mean": "%",
                "wind_speed_10m_mean": "km/h",
            },
            "daily": {
                "time": ["2026-11-18", "2026-11-19"],
                "temperature_2m_mean": [28.5, 29.0],
                "relative_humidity_2m_mean": [55.0, 60.0],
                "wind_speed_10m_mean": [5.0, 7.5],
            },
        }

    @staticmethod
    def provider_for(payload, **kwargs):
        body = json.dumps(payload).encode("utf-8")
        return OpenMeteoProvider(
            opener=lambda _request, timeout: BytesIO(body),
            sleep=lambda _delay: None,
            **kwargs,
        )

    def test_historical_daily_records_keep_units_dates_and_grid_provenance(self):
        result = self.provider_for(self.historical_payload).fetch_historical_daily(
            "28.996330",
            "77.706192",
            date(2026, 11, 18),
            date(2026, 11, 19),
        )

        self.assertEqual(len(result["records"]), 2)
        self.assertEqual(result["records"][0]["date"], date(2026, 11, 18))
        self.assertEqual(
            result["records"][0]["values"]["AIR_TEMPERATURE"],
            Decimal("28.5"),
        )
        self.assertEqual(
            result["records"][1]["values"]["RELATIVE_HUMIDITY"],
            Decimal("60.0"),
        )
        self.assertEqual(
            result["units"]["AIR_TEMPERATURE"],
            "degree_celsius",
        )
        self.assertEqual(result["timezone"], "Asia/Kolkata")
        self.assertEqual(
            result["resolved_coordinates"],
            {
                "latitude": Decimal("28.998"),
                "longitude": Decimal("77.718"),
            },
        )

    def test_null_and_provider_sentinel_values_are_missing_not_zero(self):
        self.historical_payload["daily"]["temperature_2m_mean"] = [None, -999]
        result = self.provider_for(self.historical_payload).fetch_historical_daily(
            28.9,
            77.7,
            date(2026, 11, 18),
            date(2026, 11, 19),
        )

        values = [record["values"]["AIR_TEMPERATURE"] for record in result["records"]]
        self.assertEqual(values, [None, None])

    def test_invalid_coordinates_are_rejected_before_network_request(self):
        provider = OpenMeteoProvider(
            opener=lambda *_args, **_kwargs: self.fail("network call not expected")
        )

        with self.assertRaises(OpenMeteoError) as error:
            provider.fetch_historical_daily(
                91,
                77,
                date(2026, 11, 18),
                date(2026, 11, 19),
            )
        self.assertEqual(error.exception.code, "OPEN_METEO_INVALID_COORDINATES")

    def test_invalid_period_and_datetime_values_are_rejected(self):
        provider = self.provider_for(self.historical_payload)
        with self.assertRaisesRegex(OpenMeteoError, "precedes"):
            provider.fetch_historical_daily(
                28.9,
                77.7,
                date(2026, 11, 20),
                date(2026, 11, 19),
            )
        with self.assertRaisesRegex(OpenMeteoError, "date values"):
            provider.fetch_historical_daily(
                28.9,
                77.7,
                datetime(2026, 11, 18),
                date(2026, 11, 19),
            )

    def test_invalid_response_units_and_duplicate_dates_are_rejected(self):
        wrong_units = json.loads(json.dumps(self.historical_payload))
        wrong_units["daily_units"]["relative_humidity_2m_mean"] = "fraction"
        with self.assertRaisesRegex(OpenMeteoError, "unit from Open-Meteo"):
            self.provider_for(wrong_units).fetch_historical_daily(
                28.9,
                77.7,
                date(2026, 11, 18),
                date(2026, 11, 19),
            )

        duplicate_dates = json.loads(json.dumps(self.historical_payload))
        duplicate_dates["daily"]["time"] = ["2026-11-18", "2026-11-18"]
        with self.assertRaisesRegex(OpenMeteoError, "duplicated or unordered"):
            self.provider_for(duplicate_dates).fetch_historical_daily(
                28.9,
                77.7,
                date(2026, 11, 18),
                date(2026, 11, 19),
            )

    def test_physically_invalid_measurements_are_rejected(self):
        self.historical_payload["daily"]["relative_humidity_2m_mean"][0] = 105
        with self.assertRaisesRegex(OpenMeteoError, "relative humidity"):
            self.provider_for(self.historical_payload).fetch_historical_daily(
                28.9,
                77.7,
                date(2026, 11, 18),
                date(2026, 11, 19),
            )

    def test_forecast_records_have_timezone_aware_valid_times(self):
        payload = {
            "latitude": 28.998,
            "longitude": 77.718,
            "timezone": "Asia/Kolkata",
            "utc_offset_seconds": 19800,
            "hourly_units": {
                "time": "iso8601",
                "temperature_2m": "°C",
                "relative_humidity_2m": "%",
                "wind_speed_10m": "km/h",
            },
            "hourly": {
                "time": ["2026-11-28T10:00", "2026-11-28T11:00"],
                "temperature_2m": [28.5, 29.0],
                "relative_humidity_2m": [55.0, None],
                "wind_speed_10m": [5.0, 7.5],
            },
        }
        result = self.provider_for(payload).fetch_forecast_hourly(
            28.9,
            77.7,
            forecast_days=2,
        )

        self.assertEqual(result["records"][0]["valid_at"].isoformat(), "2026-11-28T10:00:00+05:30")
        self.assertEqual(result["records"][0]["quality_status"], "VALID")
        self.assertEqual(result["records"][1]["quality_status"], "MISSING")

    def test_fetch_weather_returns_latest_complete_real_forecast_hour(self):
        payload = {
            "latitude": 28.998,
            "longitude": 77.718,
            "timezone": "Asia/Kolkata",
            "utc_offset_seconds": 19800,
            "hourly_units": {
                "time": "iso8601",
                "temperature_2m": "°C",
                "relative_humidity_2m": "%",
                "wind_speed_10m": "km/h",
            },
            "hourly": {
                "time": ["2026-11-28T10:00", "2026-11-28T11:00"],
                "temperature_2m": [28.5, 29.0],
                "relative_humidity_2m": [55.0, 60.0],
                "wind_speed_10m": [5.0, 7.5],
            },
        }
        result = self.provider_for(payload).fetch_weather(
            "28.996330,77.706192",
        )

        self.assertEqual(result["source"], "Open-Meteo")
        self.assertEqual(result["data_class"], "derived")
        self.assertEqual(result["classification"], "forecast")
        self.assertEqual(len(result["observations"]), 2)
        self.assertIsNotNone(result["valid_at"])

    def test_network_errors_use_bounded_retries(self):
        attempts = []

        def fail_once_then_return(request, timeout):
            attempts.append((request, timeout))
            if len(attempts) == 1:
                raise URLError("temporary network failure")
            return BytesIO(json.dumps(self.historical_payload).encode("utf-8"))

        provider = OpenMeteoProvider(
            opener=fail_once_then_return,
            max_attempts=2,
            sleep=lambda _delay: None,
        )
        result = provider.fetch_historical_daily(
            28.9,
            77.7,
            date(2026, 11, 18),
            date(2026, 11, 19),
        )

        self.assertEqual(result["attempts"], 2)
        self.assertEqual(len(attempts), 2)

    def test_network_failure_after_retry_limit_is_reported(self):
        provider = OpenMeteoProvider(
            opener=lambda *_args, **_kwargs: (_ for _ in ()).throw(
                URLError("offline")
            ),
            max_attempts=2,
            sleep=lambda _delay: None,
        )
        with self.assertRaises(OpenMeteoError) as error:
            provider.fetch_historical_daily(
                28.9,
                77.7,
                date(2026, 11, 18),
                date(2026, 11, 19),
            )
        self.assertEqual(error.exception.code, "OPEN_METEO_NETWORK_ERROR")

    def test_forecast_and_historical_forecast_parse_apparent_temperature(self):
        payload = {
            "latitude": 28.998,
            "longitude": 77.718,
            "timezone": "Asia/Kolkata",
            "utc_offset_seconds": 19800,
            "hourly_units": {
                "time": "iso8601",
                "temperature_2m": "°C",
                "relative_humidity_2m": "%",
                "apparent_temperature": "°C",
                "wind_speed_10m": "km/h",
            },
            "hourly": {
                "time": ["2026-11-28T10:00", "2026-11-28T11:00"],
                "temperature_2m": [28.5, 29.0],
                "relative_humidity_2m": [55.0, 58.0],
                "apparent_temperature": [29.4, 30.1],
                "wind_speed_10m": [5.0, 6.2],
            },
        }
        forecast = self.provider_for(payload).fetch_forecast_hourly(28.996330, 77.706192, forecast_days=1)
        self.assertEqual(forecast["records"][0]["values"]["APPARENT_TEMPERATURE"], Decimal("29.4"))
        self.assertEqual(forecast["units"]["APPARENT_TEMPERATURE"], "degree_celsius")

        hist_forecast = self.provider_for(payload).fetch_historical_forecast_hourly(
            28.996330,
            77.706192,
            date(2026, 11, 28),
            date(2026, 11, 28),
        )
        self.assertEqual(hist_forecast["classification"], "historical_forecast")
        self.assertEqual(hist_forecast["endpoint"], "https://historical-forecast-api.open-meteo.com/v1/forecast")
        self.assertEqual(hist_forecast["records"][1]["values"]["APPARENT_TEMPERATURE"], Decimal("30.1"))

        hist_hourly = self.provider_for(payload).fetch_historical_hourly(
            28.996330,
            77.706192,
            date(2026, 11, 28),
            date(2026, 11, 28),
        )
        self.assertEqual(hist_hourly["classification"], "historical_reanalysis")
        self.assertEqual(hist_hourly["endpoint"], "https://archive-api.open-meteo.com/v1/archive")
