from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.assessments.district_engine import (
    classify_heat_hazard,
    create_district_assessment,
    get_district_entry,
)
from apps.assessments.models import DistrictAssessment
from apps.datasets.models import DataSource
from apps.indicators.models import DistrictDemographicProfile, DistrictWeatherForecast


class StatewideDistrictAssessmentTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="statewide-user",
            password="test-password",
        )
        self.other_user = get_user_model().objects.create_user(
            username="other-user",
            password="test-password",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.weather_source = DataSource.objects.create(
            source_name="Open-Meteo Weather API",
            owner_name="Open-Meteo",
            official_url="https://open-meteo.com",
            licence_terms="CC BY 4.0",
            approval_status="APPROVED",
        )
        self.worldpop_source = DataSource.objects.create(
            source_name="WorldPop",
            owner_name="University of Southampton",
            approval_status="APPROVED",
        )
        self.meerut = get_district_entry("76128533B61760400952464")
        self.agra = get_district_entry("76128533B26296891809198")
        self.assertIsNotNone(self.meerut)
        self.assertIsNotNone(self.agra)

    def _seed_district_forecast(
        self,
        district_id: str,
        district_name: str,
        *,
        hours_ahead: int = 12,
        temp: str = "34.5",
        apparent: str = "36.2",
        rh: str = "62.0",
        wind: str = "7.5",
        valid_samples: int = 5,
    ):
        now = timezone.now()
        valid_at = now + timedelta(hours=hours_ahead)
        retrieved_at = now
        for code, val, unit in (
            ("AIR_TEMPERATURE", temp, "degree_celsius"),
            ("APPARENT_TEMPERATURE", apparent, "degree_celsius"),
            ("RELATIVE_HUMIDITY", rh, "percent"),
            ("WIND_SPEED", wind, "kilometer_per_hour"),
        ):
            DistrictWeatherForecast.objects.create(
                district_id=district_id,
                district_name=district_name,
                source=self.weather_source,
                indicator_code=code,
                value=Decimal(val),
                unit=unit,
                valid_at=valid_at,
                retrieved_at=retrieved_at,
                sample_point_count=5,
                valid_sample_count=valid_samples,
                spatial_method="interior_grid_mean_5pt",
                sample_coordinates=[],
                source_record_id=f"{district_id}:{code}:{valid_at.isoformat()}",
                quality_status="VALID",
            )

    def _seed_demographics(self, district_id: str, district_name: str, *, density: str = "1699.67"):
        DistrictDemographicProfile.objects.create(
            district_id=district_id,
            district_name=district_name,
            source=self.worldpop_source,
            dataset_name="Global2 R2025A",
            data_year=2025,
            spatial_resolution="approximately 100m source grid",
            status="AVAILABLE",
            total_population=Decimal("4449111.16"),
            area_km2=Decimal("2617.6391"),
            population_density=Decimal(density),
            children_population=Decimal("1281392.92"),
            working_age_population=Decimal("2714994.89"),
            elderly_population=Decimal("452723.26"),
            children_percentage=Decimal("28.80"),
            working_age_percentage=Decimal("61.02"),
            elderly_percentage=Decimal("10.18"),
            vulnerable_percentage=Decimal("38.98"),
            agesex_coverage=Decimal("1.0000"),
            age_sum_difference=Decimal("-0.09"),
            retrieved_at=timezone.now(),
        )

    def test_meta_returns_all_75_distinct_uttar_pradesh_districts(self):
        response = self.client.get(reverse("district-assessment-meta"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["states"], [{"name": "Uttar Pradesh", "district_count": 75}])
        districts = response.data["districts"]
        self.assertEqual(len(districts), 75)
        self.assertEqual(len({d["district_id"] for d in districts}), 75)
        self.assertEqual(len({d["district_name"] for d in districts}), 75)

    def test_hazard_classification_stays_independent_of_population_density(self):
        low_density_hazard = classify_heat_hazard(35.0, 58.0)
        self._seed_district_forecast(self.meerut["district_id"], "Meerut", temp="35.0", rh="58.0")
        self._seed_demographics(self.meerut["district_id"], "Meerut", density="8000.00")
        self._seed_district_forecast(self.agra["district_id"], "Agra", temp="35.0", rh="58.0")
        self._seed_demographics(self.agra["district_id"], "Agra", density="350.00")

        m_run = create_district_assessment(
            district_id=self.meerut["district_id"],
            user=self.user,
            assessment_mode="forecast",
            horizon_hours=24,
        )
        a_run = create_district_assessment(
            district_id=self.agra["district_id"],
            user=self.user,
            assessment_mode="forecast",
            horizon_hours=24,
        )
        self.assertEqual(m_run.risk_zone, low_density_hazard["risk_zone"])
        self.assertEqual(m_run.risk_category, a_run.risk_category)
        self.assertEqual(m_run.population_density, Decimal("8000.00"))
        self.assertEqual(a_run.population_density, Decimal("350.00"))

    def test_forecast_insufficient_samples_returns_insufficient_data_without_fabrication(self):
        self._seed_district_forecast(self.agra["district_id"], "Agra", valid_samples=2)
        response = self.client.post(
            reverse("district-assessment-list"),
            {
                "state_name": "Uttar Pradesh",
                "district_id": self.agra["district_id"],
                "assessment_mode": "forecast",
                "horizon_hours": 24,
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["status"], "INSUFFICIENT_DATA")
        self.assertEqual(response.data["data_class"], "unavailable")
        self.assertEqual(response.data["environmental_heat_hazard"]["risk_zone"], "GREY")
        self.assertIsNone(response.data["environmental_heat_hazard"]["temperature_c"])

    def test_historical_and_observational_modes_enforce_strict_data_classes(self):
        self._seed_demographics(self.meerut["district_id"], "Meerut")
        target_day = timezone.localdate() - timedelta(days=2)
        fake_hist = {
            "records": [
                {
                    "valid_at": timezone.now() - timedelta(days=2),
                    "values": {
                        "AIR_TEMPERATURE": Decimal("34.0"),
                        "RELATIVE_HUMIDITY": Decimal("55.0"),
                        "APPARENT_TEMPERATURE": Decimal("35.8"),
                        "WIND_SPEED": Decimal("6.1"),
                    },
                }
            ]
        }
        with patch("apps.assessments.district_engine.OpenMeteoProvider.fetch_historical_hourly", return_value=fake_hist):
            hist_resp = self.client.post(
                reverse("district-assessment-list"),
                {
                    "state_name": "Uttar Pradesh",
                    "district_id": self.meerut["district_id"],
                    "assessment_mode": "historical",
                    "observation_date": target_day.isoformat(),
                },
                format="json",
            )
        self.assertEqual(hist_resp.status_code, 201)
        self.assertEqual(hist_resp.data["status"], "SCORED")
        self.assertEqual(hist_resp.data["data_class"], "historical_reanalysis")
        self.assertEqual(hist_resp.data["environmental_heat_hazard"]["apparent_temperature_c"], 35.8)

        obs_resp = self.client.post(
            reverse("district-assessment-list"),
            {
                "state_name": "Uttar Pradesh",
                "district_id": self.meerut["district_id"],
                "assessment_mode": "observational",
            },
            format="json",
        )
        self.assertEqual(obs_resp.status_code, 201)
        self.assertEqual(obs_resp.data["status"], "INSUFFICIENT_DATA")
        self.assertEqual(obs_resp.data["data_class"], "unavailable")

        # Saved history scoped by user
        self.client.force_authenticate(user=self.other_user)
        other_list = self.client.get(reverse("district-assessment-list"))
        self.assertEqual(other_list.data["count"], 0)
        self.client.force_authenticate(user=self.user)
        user_list = self.client.get(reverse("district-assessment-list"))
        self.assertEqual(user_list.data["count"], 2)
        detail = self.client.get(
            reverse("district-assessment-detail", kwargs={"pk": hist_resp.data["id"]})
        )
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.data["district_name"], "Meerut")
