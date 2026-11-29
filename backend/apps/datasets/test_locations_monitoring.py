import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.datasets.models import DataSource
from apps.datasets.services.rainviewer import get_rainviewer_radar_payload
from apps.indicators.models import DistrictDemographicProfile, DistrictWeatherForecast


class _FakeHttpResponse:
    def __init__(self, body: bytes, status: int = 200):
        self._body = body
        self.status = status

    def read(self, _limit=None):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False


class LocationsMonitoringAndRadarTests(APITestCase):
    def setUp(self):
        cache.clear()
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="monitor_tester",
            email="monitor@example.com",
            password="MonitorPassword123!",
        )
        self.client.force_authenticate(self.user)
        self.source = DataSource.objects.create(
            source_name="Open-Meteo Weather API",
            owner_name="Open-Meteo",
            official_url="https://api.open-meteo.com/v1/forecast",
            approval_status="APPROVED",
            licence_terms="CC BY 4.0",
        )
        self.worldpop = DataSource.objects.create(
            source_name="WorldPop Global2 R2025A",
            owner_name="WorldPop",
            official_url="https://api.worldpop.org/v3",
            approval_status="APPROVED",
            licence_terms="CC BY 4.0",
        )

    def test_locations_monitoring_returns_all_75_up_districts_with_telemetry_and_separation(self):
        now = timezone.now()
        retrieved_at = now - timedelta(minutes=15)
        valid_at = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        meerut_id = "76128533B61760400952464"
        for idx, (code, val, unit) in enumerate(
            [
                ("AIR_TEMPERATURE", Decimal("24.6"), "degree_celsius"),
                ("APPARENT_TEMPERATURE", Decimal("24.9"), "degree_celsius"),
                ("RELATIVE_HUMIDITY", Decimal("54.0"), "percent"),
                ("WIND_SPEED", Decimal("6.2"), "kilometer_per_hour"),
                ("WIND_DIRECTION", Decimal("92.0"), "degree"),
                ("PRECIPITATION", Decimal("0.20"), "millimeter"),
                ("WEATHER_CODE", Decimal("61"), "wmo_code"),
            ]
        ):
            DistrictWeatherForecast.objects.create(
                district_id=meerut_id,
                district_name="Meerut",
                source=self.source,
                indicator_code=code,
                value=val,
                unit=unit,
                valid_at=valid_at,
                retrieved_at=retrieved_at,
                sample_point_count=5,
                valid_sample_count=5,
                spatial_method="interior_grid_mean_5pt",
                sample_coordinates=[{"lat": 28.98, "lon": 77.7}],
                source_record_id=f"{meerut_id}:{code}:{idx}",
                quality_status="VALID",
                transformation_notes="Test record",
            )
        DistrictDemographicProfile.objects.create(
            district_id=meerut_id,
            district_name="Meerut",
            source=self.worldpop,
            dataset_name="Global2 R2025A",
            data_year=2025,
            status="AVAILABLE",
            total_population=Decimal("4450000"),
            area_km2=Decimal("2610"),
            population_density=Decimal("1704.98"),
            children_population=Decimal("1280000"),
            working_age_population=Decimal("2710000"),
            elderly_population=Decimal("452700"),
            children_percentage=Decimal("28.76"),
            working_age_percentage=Decimal("60.90"),
            elderly_percentage=Decimal("10.17"),
            vulnerable_percentage=Decimal("38.93"),
            retrieved_at=retrieved_at,
        )

        resp = self.client.get(reverse("locations-monitoring"))
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["district_count"], 75)
        self.assertEqual(len(data["districts"]), 75)
        self.assertEqual(data["fresh_districts_count"], 1)
        self.assertEqual(data["missing_districts_count"], 74)
        self.assertEqual(data["selected_ground_observations"]["status"], "UNAVAILABLE")

        meerut = next(d for d in data["districts"] if d["district_id"] == meerut_id)
        self.assertEqual(meerut["freshness_status"], "FRESH")
        self.assertEqual(meerut["weather"]["temperature_c"], 24.6)
        self.assertEqual(meerut["weather"]["wind_direction_compass"], "E")
        self.assertEqual(meerut["weather"]["precipitation_mm"], 0.2)
        self.assertEqual(meerut["weather"]["weather_condition"], "Slight rain")
        self.assertEqual(meerut["demographics"]["total_population"], 4450000.0)

    def test_rainviewer_service_verifies_tiles_and_handles_unavailable_gracefully(self):
        fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 500
        meta_json = json.dumps(
            {
                "version": "2.0",
                "generated": 1795911624,
                "host": "https://tilecache.rainviewer.com",
                "radar": {
                    "past": [{"time": 1795911600, "path": "/v2/radar/testframe"}],
                    "nowcast": [],
                },
            }
        ).encode()

        def fake_opener(request, timeout=None):
            if "weather-maps.json" in request.full_url:
                return _FakeHttpResponse(meta_json, status=200)
            return _FakeHttpResponse(fake_png, status=200)

        payload = get_rainviewer_radar_payload(force_refresh=True, opener=fake_opener)
        self.assertEqual(payload["status"], "available")
        self.assertEqual(payload["max_zoom"], 7)
        self.assertFalse(payload["nowcast_available"])
        self.assertEqual(len(payload["frames"]), 1)
        self.assertGreaterEqual(payload["up_coverage"]["tiles_ok"], 4)
        self.assertEqual(
            payload["up_coverage"]["tiles_ok"],
            payload["up_coverage"]["tiles_checked"],
        )
        self.assertEqual(payload["attribution"]["url"], "https://www.rainviewer.com/")

        def failing_opener(_request, timeout=None):
            raise TimeoutError("timed out")

        unavail = get_rainviewer_radar_payload(force_refresh=True, opener=failing_opener, sleep=lambda _s: None)
        self.assertEqual(unavail["status"], "unavailable")
        self.assertEqual(unavail["frames"], [])

    def test_locations_refresh_enforces_cooldown_cache(self):
        cache.set("heatshield:locations:weather-refresh-lock:v1", "2026-11-29T00:00:00Z", timeout=600)
        with patch("apps.datasets.services.locations_monitoring.import_open_meteo_district_forecast") as mock_imp:
            resp = self.client.post(reverse("locations-monitoring-refresh"), {"force": True}, format="json")
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json()["refreshed"])
        self.assertTrue(resp.json()["cooldown_active"])
        mock_imp.assert_not_called()
