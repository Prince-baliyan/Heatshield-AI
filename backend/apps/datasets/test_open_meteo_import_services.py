from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from apps.cities.models import Area, City
from apps.datasets.models import DataIngestionRun, DataSource
from apps.datasets.providers.open_meteo import OpenMeteoError
from apps.datasets.services.open_meteo_forecast import (
    OpenMeteoForecastImportError,
    import_open_meteo_forecast,
)
from apps.indicators.models import IndicatorObservation, WeatherForecast


class OpenMeteoForecastImportTests(TestCase):
    def setUp(self):
        city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        self.area = Area.objects.create(
            city=city,
            area_name="Meerut City",
            area_type="city",
            latitude="28.996330",
            longitude="77.706192",
        )
        self.source = DataSource.objects.create(
            source_name="Open-Meteo Weather API",
            owner_name="Open-Meteo",
            official_url="https://open-meteo.com",
            licence_terms="CC BY 4.0; subject to current provider terms.",
            approval_status="APPROVED",
        )

    def test_forecast_records_are_persisted_separately_from_observations(self):
        now = timezone.now()
        forecast_result = {
            "response_body": b'{"fixture":true}',
            "request_url": "https://api.open-meteo.com/v1/forecast",
            "endpoint": "https://api.open-meteo.com/v1/forecast",
            "requested_coordinates": {
                "latitude": Decimal("28.996330"),
                "longitude": Decimal("77.706192"),
            },
            "resolved_coordinates": {
                "latitude": Decimal("28.998"),
                "longitude": Decimal("77.718"),
            },
            "timezone": "Asia/Kolkata",
            "spatial_resolution": "Provider-resolved forecast model grid point.",
            "attempts": 1,
            "records": [
                {
                    "valid_at": now + timedelta(hours=1),
                    "source_record_id": (now + timedelta(hours=1)).isoformat(),
                    "values": {
                        "AIR_TEMPERATURE": Decimal("32.5"),
                        "RELATIVE_HUMIDITY": Decimal("58.0"),
                        "WIND_SPEED": Decimal("4.0"),
                    },
                },
                {
                    "valid_at": now + timedelta(hours=2),
                    "source_record_id": (now + timedelta(hours=2)).isoformat(),
                    "values": {
                        "AIR_TEMPERATURE": Decimal("33.0"),
                        "RELATIVE_HUMIDITY": None,
                        "WIND_SPEED": Decimal("4.5"),
                    },
                },
            ],
        }

        class FakeProvider:
            def fetch_forecast_hourly(self, *args, **kwargs):
                return forecast_result

        result = import_open_meteo_forecast(
            area_id=self.area.pk,
            provider=FakeProvider(),
        )

        self.assertEqual(result["status"], "PARTIAL")
        self.assertEqual(result["records_created"], 6)
        self.assertEqual(result["records_missing"], 1)
        self.assertEqual(WeatherForecast.objects.count(), 6)
        self.assertEqual(IndicatorObservation.objects.count(), 0)
        self.assertEqual(DataIngestionRun.objects.count(), 1)
        self.assertEqual(
            WeatherForecast.objects.get(
                indicator_code="RELATIVE_HUMIDITY",
                valid_at=forecast_result["records"][1]["valid_at"],
            ).quality_status,
            "MISSING",
        )

    def test_provider_failure_is_recorded_without_fallback_data(self):
        class FailingProvider:
            def fetch_forecast_hourly(self, *args, **kwargs):
                raise OpenMeteoError(
                    "provider unavailable",
                    code="OPEN_METEO_NETWORK_ERROR",
                )

        with self.assertRaises(OpenMeteoForecastImportError):
            import_open_meteo_forecast(
                area_id=self.area.pk,
                provider=FailingProvider(),
            )

        run = DataIngestionRun.objects.get()
        self.assertEqual(run.status, "FAILED")
        self.assertEqual(run.error_code, "OPEN_METEO_NETWORK_ERROR")
        self.assertEqual(WeatherForecast.objects.count(), 0)
        self.assertEqual(IndicatorObservation.objects.count(), 0)

    def test_forecast_model_rejects_valid_null_values(self):
        forecast = WeatherForecast(
            area=self.area,
            source=self.source,
            indicator_code="AIR_TEMPERATURE",
            value=None,
            unit="degree_celsius",
            valid_at=timezone.now() + timedelta(hours=1),
            retrieved_at=timezone.now(),
            source_record_id="AIR_TEMPERATURE:missing",
            spatial_resolution="Provider grid point",
            quality_status="VALID",
        )
        with self.assertRaises(ValidationError):
            forecast.full_clean()

    def test_duplicate_identical_forecast_payload_skips_duplicate_rows(self):
        now = timezone.now()
        forecast_result = {
            "response_body": b'{"fixture":"dedupe-test"}',
            "request_url": "https://api.open-meteo.com/v1/forecast",
            "endpoint": "https://api.open-meteo.com/v1/forecast",
            "requested_coordinates": {
                "latitude": Decimal("28.996330"),
                "longitude": Decimal("77.706192"),
            },
            "resolved_coordinates": {
                "latitude": Decimal("28.998"),
                "longitude": Decimal("77.718"),
            },
            "timezone": "Asia/Kolkata",
            "spatial_resolution": "Provider-resolved forecast model grid point.",
            "attempts": 1,
            "records": [
                {
                    "valid_at": now + timedelta(hours=1),
                    "source_record_id": (now + timedelta(hours=1)).isoformat(),
                    "values": {
                        "AIR_TEMPERATURE": Decimal("32.5"),
                        "RELATIVE_HUMIDITY": Decimal("58.0"),
                        "WIND_SPEED": Decimal("4.0"),
                    },
                },
            ],
        }

        class FakeProvider:
            def fetch_forecast_hourly(self, *args, **kwargs):
                return forecast_result

        first = import_open_meteo_forecast(area_id=self.area.pk, provider=FakeProvider())
        second = import_open_meteo_forecast(area_id=self.area.pk, provider=FakeProvider())

        self.assertEqual(first["records_created"], 3)
        self.assertFalse(first["duplicate_skipped"])
        self.assertEqual(second["records_created"], 0)
        self.assertTrue(second["duplicate_skipped"])
        self.assertEqual(WeatherForecast.objects.count(), 3)
