from datetime import timedelta

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient, APITestCase

from apps.cities.models import Area, City
from apps.datasets.models import DataIngestionRun, DataSource, Dataset
from apps.indicators.models import IndicatorObservation, WeatherForecast
from apps.assessments.engine import assess_area
from apps.assessments.models import AssessmentIndicator
from apps.assessments.serializers import AssessmentIndicatorSerializer


class DataReadinessAPITests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(
            username="readiness-user",
            password="test-password",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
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
            licence_terms="CC BY 4.0; use subject to provider terms.",
            approval_status="APPROVED",
        )
        now = timezone.now()
        self.dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Open-Meteo daily archive test",
            data_class="derived",
            spatial_resolution="city-level model grid point",
            coverage_start=now.date(),
            coverage_end=now.date(),
            retrieved_at=now,
            file_hash="test-hash",
            transformation_notes="Test fixture; not a live observation.",
            is_active=True,
        )

    def test_readiness_requires_authentication(self):
        client = APIClient()
        response = client.get(reverse("data-readiness"))
        self.assertIn(response.status_code, (401, 403))

    def test_readiness_reports_actual_observation_ingestion_and_coverage_state(self):
        now = timezone.now()
        today = timezone.localdate()
        for indicator_code, value, unit in (
            ("AIR_TEMPERATURE", "31.2", "degree_celsius"),
            ("RELATIVE_HUMIDITY", "58.0", "percent"),
        ):
            IndicatorObservation.objects.create(
                area=self.area,
                dataset=self.dataset,
                indicator_code=indicator_code,
                period_start=today,
                period_end=today,
                source_record_id=f"{indicator_code}:{today.isoformat()}",
                retrieved_at=now,
                raw_value_numeric=value,
                raw_unit=unit,
                quality_status="VALID",
                notes="Test fixture only.",
            )

        assessment_run = assess_area(self.area, source="observations")
        temp_snapshot = AssessmentIndicator.objects.get(
            assessment_run=assessment_run,
            indicator_code="AIR_TEMPERATURE",
        )
        self.assertIsNotNone(temp_snapshot.source_observation_id)
        serialized_snapshot = AssessmentIndicatorSerializer(temp_snapshot).data
        self.assertEqual(
            serialized_snapshot["source_observation_id"],
            temp_snapshot.source_observation_id,
        )

        successful_run = DataIngestionRun.objects.create(
            source=self.source,
            area=self.area,
            dataset=self.dataset,
            operation="historical",
            status="SUCCEEDED",
            started_at=now - timedelta(minutes=1),
            completed_at=now,
            records_received=2,
            records_created=2,
            message="Fixture run",
        )
        DataIngestionRun.objects.create(
            source=self.source,
            area=self.area,
            operation="forecast",
            status="FAILED",
            started_at=now - timedelta(seconds=30),
            completed_at=now,
            error_code="TEST_PROVIDER_FAILURE",
            message="Fixture failure",
        )
        WeatherForecast.objects.create(
            area=self.area,
            source=self.source,
            indicator_code="AIR_TEMPERATURE",
            value="32.5",
            unit="degree_celsius",
            valid_at=now + timedelta(hours=1),
            retrieved_at=now,
            source_record_id="AIR_TEMPERATURE:fixture",
            spatial_resolution="Provider grid point",
            quality_status="VALID",
            transformation_notes="Test fixture only.",
        )

        response = self.client.get(reverse("data-readiness"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["assessment_ready_area_count"], 1)
        self.assertEqual(response.data["available_indicators"], [
            "AIR_TEMPERATURE",
            "RELATIVE_HUMIDITY",
        ])
        self.assertEqual(response.data["available_forecast_indicators"], [
            "AIR_TEMPERATURE",
        ])
        self.assertEqual(
            response.data["last_successful_ingestion"]["id"],
            successful_run.pk,
        )
        self.assertEqual(response.data["failed_ingestion_run_count"], 1)
        self.assertEqual(response.data["invalid_observation_count"], 0)
        self.assertFalse(
            response.data["geographic_coverage"]["district_coverage_available"]
        )
        self.assertEqual(response.data["geographic_coverage"]["point_area_count"], 1)

    def test_illustrative_observations_do_not_appear_as_available_real_data(self):
        illustrative_source = DataSource.objects.create(
            source_name="Demo fixture",
            owner_name="HeatShield",
            approval_status="APPROVED",
        )
        illustrative_dataset = Dataset.objects.create(
            source=illustrative_source,
            dataset_name="Illustrative data",
            data_class="illustrative",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        IndicatorObservation.objects.create(
            area=self.area,
            dataset=illustrative_dataset,
            indicator_code="AIR_TEMPERATURE",
            period_start=timezone.localdate(),
            period_end=timezone.localdate(),
            raw_value_numeric="39.0",
            raw_unit="degree_celsius",
            quality_status="VALID",
            notes="Test fixture only.",
        )

        response = self.client.get(reverse("data-readiness"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["available_indicators"], [])
        self.assertEqual(response.data["assessment_ready_area_count"], 0)

    def test_ineligible_daily_means_are_stored_but_not_used_for_assessment(self):
        self.dataset.assessment_eligible = False
        self.dataset.save()
        today = timezone.localdate()
        for indicator_code, value, unit in (
            ("AIR_TEMPERATURE", "31.2", "degree_celsius"),
            ("RELATIVE_HUMIDITY", "58.0", "percent"),
        ):
            IndicatorObservation.objects.create(
                area=self.area,
                dataset=self.dataset,
                indicator_code=indicator_code,
                period_start=today,
                period_end=today,
                raw_value_numeric=value,
                raw_unit=unit,
                quality_status="VALID",
                notes="Daily mean fixture pending method compatibility review.",
            )

        response = self.client.get(reverse("data-readiness"))
        assessment_run = assess_area(self.area, source="observations")
        temp_snapshot = AssessmentIndicator.objects.get(
            assessment_run=assessment_run,
            indicator_code="AIR_TEMPERATURE",
        )

        self.assertEqual(response.data["available_indicators"], [
            "AIR_TEMPERATURE",
            "RELATIVE_HUMIDITY",
        ])
        self.assertEqual(response.data["assessment_eligible_indicators"], [])
        self.assertEqual(response.data["assessment_ready_area_count"], 0)
        self.assertEqual(temp_snapshot.quality_status, "MISSING")
        self.assertIsNone(temp_snapshot.source_observation_id)
