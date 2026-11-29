import json
from decimal import Decimal
from io import BytesIO
from unittest.mock import patch
from urllib.error import URLError

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from apps.datasets.providers.worldpop import WorldPopClient, WorldPopError
from apps.datasets.services.worldpop_import import import_worldpop_district_demographics
from apps.indicators.models import DistrictDemographicProfile


def _fake_worldpop_payload(*, total=1000.0, area_km2=100.0, year=2025):
    # Distribute 1000 people cleanly across all 20 age brackets (m+f):
    # Children (00,01,05,10): 300 (30.0%)
    # Working age (15..55): 600 (60.0%)
    # Elderly (60..90): 100 (10.0%)
    bands = {}
    for code in ("00", "01", "05", "10"):
        bands[f"f_{code}"] = 37.5
        bands[f"m_{code}"] = 37.5
    for idx, code in enumerate(("15", "20", "25", "30", "35", "40", "45", "50", "55")):
        per_sex = 35.0 if idx < 6 else 30.0  # 6*70 + 3*60 = 420 + 180 = 600
        bands[f"f_{code}"] = per_sex
        bands[f"m_{code}"] = per_sex
    for idx, code in enumerate(("60", "65", "70", "75", "80", "85", "90")):
        per_sex = 10.0 if idx < 3 else 5.0  # 3*20 + 4*10 = 60 + 40 = 100
        bands[f"f_{code}"] = per_sex
        bands[f"m_{code}"] = per_sex
    return {
        "total_population": total,
        "total_population_all": total,
        "area_km2": area_km2,
        "population_density": total / area_km2,
        "data_year": year,
        "data_source": "WorldPop Global2 R2025A, 100 m",
        "agesex_coverage": 1.0,
        "agesex_pyramid": [],
        "bands": bands,
        "processing_time_ms": 120,
        "task_id": "wp-test-task",
    }


class WorldPopIntegrationTests(TestCase):
    def test_worldpop_client_aggregates_age_vulnerability_bands_accurately(self):
        payload = _fake_worldpop_payload(total=1000.0, area_km2=200.0, year=2025)
        body = json.dumps(payload).encode("utf-8")
        client = WorldPopClient(opener=lambda _req, timeout: BytesIO(body), sleep=lambda _: None)

        result = client.fetch_polygon_agesex(
            {
                "type": "Polygon",
                "coordinates": [[[77.0, 28.0], [77.1, 28.0], [77.1, 28.1], [77.0, 28.1], [77.0, 28.0]]],
            },
            year=2025,
        )
        self.assertEqual(result["total_population"], Decimal("1000.00"))
        self.assertEqual(result["population_density"], Decimal("5.00"))
        self.assertEqual(result["children_population"], Decimal("300.00"))
        self.assertEqual(result["working_age_population"], Decimal("600.00"))
        self.assertEqual(result["elderly_population"], Decimal("100.00"))
        self.assertEqual(result["children_percentage"], Decimal("30.00"))
        self.assertEqual(result["working_age_percentage"], Decimal("60.00"))
        self.assertEqual(result["elderly_percentage"], Decimal("10.00"))
        self.assertEqual(result["vulnerable_percentage"], Decimal("40.00"))
        self.assertEqual(result["age_sum_difference"], Decimal("0.00"))

    def test_worldpop_import_caches_results_and_records_failures_without_fabrication(self):
        payload = _fake_worldpop_payload(total=4449111.16, area_km2=2617.6391, year=2025)
        body = json.dumps(payload).encode("utf-8")
        calls = []

        def opener(req, timeout):
            calls.append(req.full_url)
            return BytesIO(body)

        client = WorldPopClient(opener=opener, sleep=lambda _: None)
        first = import_worldpop_district_demographics(
            district_names=["Meerut"],
            client=client,
            max_workers=1,
        )
        self.assertEqual(first["fetched_succeeded"], 1)
        self.assertEqual(first["fetched_failed"], 0)
        self.assertEqual(len(calls), 1)

        # Second call within cache window skips API call
        second = import_worldpop_district_demographics(
            district_names=["Meerut"],
            client=client,
            max_workers=1,
        )
        self.assertEqual(second["cached_skipped"], 1)
        self.assertEqual(len(calls), 1)

        # Failure for Agra records FAILED without fabricating population numbers
        failing_client = WorldPopClient(
            opener=lambda _req, timeout: (_ for _ in ()).throw(URLError("timeout")),
            max_attempts=1,
            sleep=lambda _: None,
        )
        fail_res = import_worldpop_district_demographics(
            district_names=["Agra"],
            client=failing_client,
            max_workers=1,
        )
        self.assertEqual(fail_res["fetched_failed"], 1)
        agra = DistrictDemographicProfile.objects.get(district_name="Agra")
        self.assertEqual(agra.status, "FAILED")
        self.assertIsNone(agra.total_population)

        # Verify /api/v1/district-risk/ and /api/v1/district-demographics/ expose Meerut and NO DATA for Agra
        risk_resp = APIClient().get(reverse("district-risk"))
        self.assertEqual(risk_resp.status_code, 200)
        by_name = {d["district_name"]: d for d in risk_resp.data["districts"]}
        self.assertEqual(by_name["Meerut"]["demographics"]["status"], "AVAILABLE")
        self.assertEqual(by_name["Meerut"]["demographics"]["data_year"], 2025)
        self.assertEqual(by_name["Meerut"]["demographics"]["vulnerable_percentage"], 40.0)
        self.assertEqual(by_name["Agra"]["demographics"]["status"], "FAILED")
        self.assertIsNone(by_name["Agra"]["demographics"]["total_population"])

        demo_resp = APIClient().get(reverse("district-demographics"))
        self.assertEqual(demo_resp.status_code, 200)
        self.assertEqual(demo_resp.data["available_count"], 1)
        self.assertEqual(demo_resp.data["failed_count"], 1)

    def test_admin_refresh_endpoint_requires_admin(self):
        user = get_user_model().objects.create_user(username="wp-student", password="pw")
        client = APIClient()
        client.force_authenticate(user=user)
        resp = client.post(reverse("admin-district-demographics-refresh"), {}, format="json")
        self.assertEqual(resp.status_code, 403)
