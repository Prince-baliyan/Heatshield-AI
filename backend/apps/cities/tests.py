from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.assessments.models import AssessmentIndicator, AssessmentRun
from apps.datasets.models import DataSource, Dataset
from apps.indicators.models import IndicatorObservation
from .models import Area, City
from .readiness import compute_area_readiness


class CityModelTests(SimpleTestCase):
    def test_str_and_clean_normalize_identity(self):
        city = City(
            name=" Meerut ",
            state_name=" Uttar Pradesh ",
            country_code="in",
            status="ACTIVE",
        )
        city.clean()

        self.assertEqual(str(city), "Meerut, Uttar Pradesh")
        self.assertEqual(city.country_code, "IN")

    def test_invalid_latitude_is_rejected(self):
        city = City(name="Meerut", state_name="Uttar Pradesh", country_code="IN")
        area = Area(city=city, area_name="Meerut city level", latitude=91)

        with self.assertRaises(ValidationError):
            area.clean()

    def test_city_area_type_is_accepted(self):
        area = Area(area_name="Meerut city level", area_type="city")
        area.clean()
        self.assertEqual(area.area_type, "city")

    def test_ward_area_type_is_accepted(self):
        area = Area(area_name="Verified ward", area_type="ward")
        area.clean()
        self.assertEqual(area.area_type, "ward")

    def test_unknown_area_type_is_rejected_by_clean(self):
        area = Area(area_name="Unknown unit", area_type="district")

        with self.assertRaises(ValidationError):
            area.clean()

    def test_unknown_area_type_is_rejected_by_save(self):
        area = Area(area_name="Unknown unit", area_type="district")

        with self.assertRaises(ValidationError):
            area.save()

    def test_longitude_range_is_rejected(self):
        area = Area(area_name="Meerut city level", longitude=181)

        with self.assertRaises(ValidationError):
            area.clean()

    def test_area_save_enforces_latitude_range(self):
        city = City(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        area = Area(
            city=city,
            area_name="Meerut City",
            area_type="city",
            latitude=Decimal("91"),
        )

        with self.assertRaises(ValidationError):
            area.save()


class CityDatabaseTests(TestCase):
    def test_city_identity_is_unique(self):
        City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )

        with self.assertRaises(ValidationError) as error:
            City.objects.create(
                name="Meerut",
                state_name="Uttar Pradesh",
                country_code="IN",
                status="ACTIVE",
            )

        self.assertIn("__all__", error.exception.message_dict)

    def test_city_save_requires_status(self):
        city = City(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status=" ",
        )

        with self.assertRaises(ValidationError) as error:
            city.save()

        self.assertIn("status", error.exception.message_dict)


class DemoCitySetupTests(TestCase):
    def test_initial_setup_creates_city_and_city_level_area(self):
        call_command("setup_demo_city")

        city = City.objects.get(name="Meerut", state_name="Uttar Pradesh")
        area = Area.objects.get(city=city, area_name="Meerut City")

        self.assertEqual(city.country_code, "IN")
        self.assertEqual(city.status, "ACTIVE")
        self.assertEqual(area.area_type, "city")
        self.assertIsNone(area.area_code)
        self.assertIsNone(area.latitude)
        self.assertIsNone(area.longitude)

    def test_repeated_setup_does_not_create_duplicates(self):
        call_command("setup_demo_city")
        call_command("setup_demo_city")

        self.assertEqual(City.objects.filter(name="Meerut").count(), 1)
        self.assertEqual(
            Area.objects.filter(city__name="Meerut", area_name="Meerut City").count(),
            1,
        )

    def test_setup_does_not_overwrite_existing_city_or_area(self):
        city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="CUSTOM_STATUS",
        )
        area = Area.objects.create(
            city=city,
            area_name="Meerut City",
            area_type="city",
        )

        call_command("setup_demo_city")

        city.refresh_from_db()
        area.refresh_from_db()
        self.assertEqual(city.status, "CUSTOM_STATUS")
        self.assertEqual(area.area_type, "city")
        self.assertEqual(City.objects.count(), 1)
        self.assertEqual(Area.objects.count(), 1)

    def test_setup_creates_no_ward_or_observation_records(self):
        call_command("setup_demo_city")

        self.assertFalse(Area.objects.filter(area_type="ward").exists())
        self.assertFalse(IndicatorObservation.objects.exists())

    def test_setup_does_not_replace_an_existing_ward_named_meerut_city(self):
        city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        Area.objects.create(
            city=city,
            area_name="Meerut City",
            area_type="ward",
        )

        with self.assertRaises(ValueError):
            call_command("setup_demo_city")

        self.assertEqual(Area.objects.filter(area_type="ward").count(), 1)


class CityAreaAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        self.area = Area.objects.create(
            city=self.city,
            area_name="Meerut City",
            area_type="city",
        )

    def test_city_list_success(self):
        self._make_area_ready(self.area)
        response = self.client.get(reverse("city-list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Meerut")
        self.assertEqual(response.data["results"][0]["country_code"], "IN")
        self.assertEqual(
            response.data["results"][0]["coverage"],
            {
                "status": "SUPPORTED",
                "ready_area_count": 1,
                "total_area_count": 1,
                "required_indicators": [
                    "AIR_TEMPERATURE",
                    "RELATIVE_HUMIDITY",
                ],
            },
        )

    def test_city_list_empty_database(self):
        Area.objects.all().delete()
        City.objects.all().delete()

        response = self.client.get(reverse("city-list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_area_list_success_and_city_filter(self):
        response = self.client.get(
            reverse("area-list"),
            {"city_id": self.city.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["area_name"], "Meerut City")
        self.assertEqual(response.data["results"][0]["city_id"], self.city.pk)
        self.assertEqual(response.data["results"][0]["city"]["name"], "Meerut")
        self.assertNotIn("coverage", response.data["results"][0]["city"])
        self.assertIn("assessment_ready", response.data["results"][0])
        self.assertIn("readiness_status", response.data["results"][0])
        self.assertIn("readiness_reasons", response.data["results"][0])

    def test_area_detail_success(self):
        response = self.client.get(reverse("area-detail", kwargs={"pk": self.area.pk}))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["id"], self.area.pk)
        self.assertEqual(response.data["area_name"], "Meerut City")
        self.assertIn("assessment_ready", response.data)
        self.assertIn("readiness_status", response.data)
        self.assertIn("geometry_limitation", response.data)

    def test_area_detail_not_found(self):
        response = self.client.get(reverse("area-detail", kwargs={"pk": 999999}))

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["error"]["code"], "AREA_NOT_FOUND")

    def test_area_list_empty_for_existing_city(self):
        Area.objects.all().delete()

        response = self.client.get(
            reverse("area-list"),
            {"city_id": self.city.pk},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_city_specific_area_list_empty_for_existing_city(self):
        Area.objects.all().delete()

        response = self.client.get(
            reverse("city-area-list", kwargs={"city_id": self.city.pk})
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_city_and_area_lists_support_pagination(self):
        self._make_area_ready(self.area)
        for index in range(21):
            city = City.objects.create(
                name=f"City {index}",
                state_name="Test State",
                country_code="IN",
                status="ACTIVE",
            )
            area = Area.objects.create(
                city=city,
                area_name=f"Area {index}",
                area_type="city",
            )
            self._make_area_ready(area)

        city_response = self.client.get(reverse("city-list"), {"page_size": 1})
        area_response = self.client.get(reverse("area-list"), {"page_size": 1})

        self.assertEqual(city_response.status_code, 200)
        self.assertEqual(city_response.data["count"], 22)
        self.assertEqual(len(city_response.data["results"]), 1)
        self.assertIsNotNone(city_response.data["next"])

        self.assertEqual(area_response.status_code, 200)
        self.assertEqual(area_response.data["count"], 22)
        self.assertEqual(len(area_response.data["results"]), 1)
        self.assertIsNotNone(area_response.data["next"])

    def test_city_area_list_unknown_city_returns_404(self):
        response = self.client.get(
            reverse("city-area-list", kwargs={"city_id": 999999})
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["error"]["code"], "CITY_NOT_FOUND")

    def test_invalid_city_filter_is_rejected(self):
        response = self.client.get(
            reverse("area-list"),
            {"city_id": "invalid"},
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_CITY_ID")

    def test_inactive_cities_and_their_areas_are_not_listed(self):
        self._make_area_ready(self.area)
        inactive_city = City.objects.create(
            name="Inactive City",
            state_name="Test State",
            country_code="IN",
            status="INACTIVE",
        )
        Area.objects.create(
            city=inactive_city,
            area_name="Inactive Area",
            area_type="city",
        )

        city_response = self.client.get(reverse("city-list"))
        area_response = self.client.get(reverse("area-list"))
        city_area_response = self.client.get(
            reverse("city-area-list", kwargs={"city_id": inactive_city.pk})
        )

        self.assertEqual(city_response.data["count"], 1)
        self.assertNotIn(
            "Inactive City",
            [item["name"] for item in city_response.data["results"]],
        )
        self.assertEqual(area_response.data["count"], 1)
        self.assertNotIn(
            "Inactive Area",
            [item["area_name"] for item in area_response.data["results"]],
        )
        self.assertEqual(city_area_response.status_code, 404)

    def test_city_and_area_endpoints_are_read_only(self):
        for url in (
            reverse("city-list"),
            reverse("area-list"),
            reverse("city-area-list", kwargs={"city_id": self.city.pk}),
        ):
            post_response = self.client.post(url, {}, format="json")
            self.assertEqual(post_response.status_code, 405)

    def _make_area_ready(self, area):
        area.latitude = Decimal("28.996330")
        area.longitude = Decimal("77.706192")
        area.save()
        source = DataSource.objects.create(
            source_name=f"Ready source for area {area.pk}",
            owner_name="Test owner",
            approval_status="APPROVED",
        )
        dataset = Dataset.objects.create(
            source=source,
            dataset_name=f"Ready dataset for area {area.pk}",
            data_class="derived",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        day = timezone.localdate() - timedelta(days=1)
        IndicatorObservation.objects.create(
            area=area,
            dataset=dataset,
            indicator_code="AIR_TEMPERATURE",
            period_start=day,
            period_end=day,
            raw_value_numeric=Decimal("32.0"),
            raw_unit="degree_celsius",
            quality_status="VALID",
        )
        IndicatorObservation.objects.create(
            area=area,
            dataset=dataset,
            indicator_code="RELATIVE_HUMIDITY",
            period_start=day,
            period_end=day,
            raw_value_numeric=Decimal("60.0"),
            raw_unit="percent",
            quality_status="VALID",
        )


class SetAreaRepresentativePointCommandTests(TestCase):
    def setUp(self):
        self.city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        self.area = Area.objects.create(
            city=self.city,
            area_name="Meerut City",
            area_type="city",
            latitude=Decimal("28.996330"),
            longitude=Decimal("77.706192"),
        )

    def test_command_sets_documented_nominatim_coordinates(self):
        from apps.cities.coordinates import MEERUT_CITY_POINT

        call_command("set_area_representative_point", area_id=self.area.pk)

        self.area.refresh_from_db()
        self.assertEqual(self.area.latitude, MEERUT_CITY_POINT["latitude"])
        self.assertEqual(self.area.longitude, MEERUT_CITY_POINT["longitude"])

    def test_command_does_not_overwrite_different_coordinates_without_replace(self):
        self.area.latitude = Decimal("28.123456")
        self.area.longitude = Decimal("77.123456")
        self.area.save()

        call_command("set_area_representative_point", area_id=self.area.pk)

        self.area.refresh_from_db()
        self.assertEqual(self.area.latitude, Decimal("28.123456"))
        self.assertEqual(self.area.longitude, Decimal("77.123456"))

    def test_command_overwrites_coordinates_with_replace_flag(self):
        from apps.cities.coordinates import MEERUT_CITY_POINT

        self.area.latitude = Decimal("28.123456")
        self.area.longitude = Decimal("77.123456")
        self.area.save()

        call_command("set_area_representative_point", area_id=self.area.pk, replace=True)

        self.area.refresh_from_db()
        self.assertEqual(self.area.latitude, MEERUT_CITY_POINT["latitude"])
        self.assertEqual(self.area.longitude, MEERUT_CITY_POINT["longitude"])

    def test_command_rejects_non_meerut_city(self):
        other_city = City.objects.create(
            name="Agra",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        other_area = Area.objects.create(
            city=other_city,
            area_name="Agra City",
            area_type="city",
        )

        with self.assertRaises(Exception):
            call_command("set_area_representative_point", area_id=other_area.pk)


class AreaComparisonAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        self.area1 = Area.objects.create(
            city=self.city,
            area_name="Meerut City",
            area_type="city",
            latitude=Decimal("28.996330"),
            longitude=Decimal("77.706192"),
        )
        self.area2 = Area.objects.create(
            city=self.city,
            area_name="Meerut Cantt",
            area_type="city",
            latitude=Decimal("28.990000"),
            longitude=Decimal("77.700000"),
        )

    def test_successful_area_comparison_with_comma_separated_ids(self):
        response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},{self.area2.pk}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["comparison_count"], 2)
        self.assertEqual(len(response.data["results"]), 2)
        self.assertIn("caveats", response.data)

    def test_successful_area_comparison_with_multiple_params(self):
        response = self.client.get(
            f"{reverse('area-compare')}?area_id={self.area1.pk}&area_id={self.area2.pk}"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["comparison_count"], 2)

    def test_fewer_than_two_distinct_areas_returns_400(self):
        response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk}"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_COMPARISON_REQUEST")

        duplicate_response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},{self.area1.pk}"},
        )
        self.assertEqual(duplicate_response.status_code, 400)

    def test_invalid_area_id_format_returns_400(self):
        response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},invalid"},
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_COMPARISON_REQUEST")

    def test_unknown_area_id_returns_404(self):
        response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},999999"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.data["error"]["code"], "AREA_NOT_FOUND")

    def test_anonymous_comparison_hides_assessments_and_ranking(self):
        user = get_user_model().objects.create_user(
            username="compare-owner",
            password="test-only-password",
        )
        run = AssessmentRun.objects.create(
            area=self.area1,
            user=user,
            method_version="weighted-relative-index-v1",
            configuration_version="config-v1",
            score=Decimal("72.50"),
            risk_category="illustrative_high",
            data_coverage=Decimal("100.00"),
            data_class="derived",
            status="SCORED",
            run_at=timezone.now(),
        )
        AssessmentIndicator.objects.create(
            assessment_run=run,
            indicator_code="AIR_TEMPERATURE",
            input_value_numeric=Decimal("39.50"),
            normalized_value=Decimal("0.7250"),
            weight_used=Decimal("0.7000"),
            contribution=Decimal("0.5075"),
            quality_status="VALID",
            explanation="Stored temperature",
        )

        response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},{self.area2.pk}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(response.data["results"][0]["latest_assessment"])
        self.assertIsNone(response.data["results"][1]["latest_assessment"])
        self.assertEqual(response.data["vulnerability_ranking"], [])

    def test_session_authenticated_comparison_returns_user_owned_assessments_and_ranking(self):
        user1 = get_user_model().objects.create_user(
            username="compare-user1",
            password="test-only-password",
        )
        user2 = get_user_model().objects.create_user(
            username="compare-user2",
            password="test-only-password",
        )
        run1 = AssessmentRun.objects.create(
            area=self.area1,
            user=user1,
            method_version="weighted-relative-index-v1",
            configuration_version="config-v1",
            score=Decimal("40.00"),
            risk_category="illustrative_moderate",
            data_coverage=Decimal("100.00"),
            data_class="derived",
            status="SCORED",
            run_at=timezone.now(),
        )
        run2 = AssessmentRun.objects.create(
            area=self.area2,
            user=user1,
            method_version="weighted-relative-index-v1",
            configuration_version="config-v1",
            score=Decimal("75.00"),
            risk_category="illustrative_high",
            data_coverage=Decimal("100.00"),
            data_class="derived",
            status="SCORED",
            run_at=timezone.now(),
        )
        for run in (run1, run2):
            AssessmentIndicator.objects.create(
                assessment_run=run,
                indicator_code="AIR_TEMPERATURE",
                input_value_numeric=Decimal("35.00"),
                normalized_value=Decimal("0.5000"),
                weight_used=Decimal("0.7000"),
                contribution=Decimal("0.3500"),
                quality_status="VALID",
                explanation="Stored temperature",
            )
        # User 2 has a different score on area1; must not leak to User 1
        user2_run = AssessmentRun.objects.create(
            area=self.area1,
            user=user2,
            method_version="weighted-relative-index-v1",
            configuration_version="config-v1",
            score=Decimal("95.00"),
            risk_category="illustrative_high",
            data_coverage=Decimal("100.00"),
            data_class="derived",
            status="SCORED",
            run_at=timezone.now(),
        )
        AssessmentIndicator.objects.create(
            assessment_run=user2_run,
            indicator_code="AIR_TEMPERATURE",
            input_value_numeric=Decimal("44.00"),
            normalized_value=Decimal("0.9500"),
            weight_used=Decimal("0.7000"),
            contribution=Decimal("0.6650"),
            quality_status="VALID",
            explanation="User 2 temperature",
        )

        self.assertTrue(
            self.client.login(username="compare-user1", password="test-only-password")
        )
        response = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},{self.area2.pk}"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["results"][0]["latest_assessment"]["id"], run1.pk)
        self.assertEqual(response.data["results"][1]["latest_assessment"]["id"], run2.pk)
        ranking = response.data["vulnerability_ranking"]
        self.assertEqual(len(ranking), 2)
        self.assertEqual(ranking[0]["area_id"], self.area2.pk)
        self.assertEqual(ranking[0]["rank"], 1)
        self.assertEqual(ranking[1]["area_id"], self.area1.pk)
        self.assertEqual(ranking[1]["rank"], 2)

        # Verify User 2 sees only their own assessment on area1 and None on area2
        self.client.logout()
        self.assertTrue(
            self.client.login(username="compare-user2", password="test-only-password")
        )
        user2_resp = self.client.get(
            reverse("area-compare"),
            {"area_ids": f"{self.area1.pk},{self.area2.pk}"},
        )
        self.assertEqual(user2_resp.status_code, 200)
        self.assertEqual(user2_resp.data["results"][0]["latest_assessment"]["id"], user2_run.pk)
        self.assertIsNone(user2_resp.data["results"][1]["latest_assessment"])
        self.assertEqual(len(user2_resp.data["vulnerability_ranking"]), 1)
        self.assertEqual(user2_resp.data["vulnerability_ranking"][0]["area_id"], self.area1.pk)


class AreaReadinessTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        self.area = Area.objects.create(
            city=self.city,
            area_name="Meerut City",
            area_type="city",
            latitude=Decimal("28.996330"),
            longitude=Decimal("77.706192"),
        )
        self.source = DataSource.objects.create(
            source_name="Readiness test source",
            owner_name="Test owner",
            approval_status="APPROVED",
        )
        self.dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Readiness test dataset",
            data_class="derived",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )

    def _add_obs(
        self,
        code,
        value,
        unit,
        day,
        *,
        area=None,
        dataset=None,
        quality_status="VALID",
    ):
        return IndicatorObservation.objects.create(
            area=area or self.area,
            dataset=dataset or self.dataset,
            indicator_code=code,
            period_start=day,
            period_end=day,
            raw_value_numeric=value,
            raw_unit=unit,
            quality_status=quality_status,
        )

    def test_ready_when_all_required_indicators_have_fresh_valid_aligned_observations(self):
        day = timezone.localdate() - timedelta(days=1)
        self._add_obs("AIR_TEMPERATURE", Decimal("32.0"), "degree_celsius", day)
        self._add_obs("RELATIVE_HUMIDITY", Decimal("60.0"), "percent", day)

        readiness = compute_area_readiness(self.area)

        self.assertTrue(readiness["is_assessment_ready"])
        self.assertEqual(readiness["readiness_status"], "READY")
        self.assertEqual(readiness["readiness_reasons"], [])
        self.assertEqual(readiness["freshness_status"], "FRESH")

    def test_not_ready_when_all_indicators_have_only_stale_observations(self):
        stale_day = timezone.localdate() - timedelta(days=10)
        self._add_obs("AIR_TEMPERATURE", Decimal("32.0"), "degree_celsius", stale_day)
        self._add_obs("RELATIVE_HUMIDITY", Decimal("60.0"), "percent", stale_day)

        readiness = compute_area_readiness(self.area)

        self.assertFalse(readiness["is_assessment_ready"])
        self.assertEqual(readiness["readiness_status"], "NOT_READY")
        self.assertEqual(readiness["freshness_status"], "STALE")

    def test_not_ready_when_shared_stale_period_exists_with_unaligned_fresh_periods(self):
        today = timezone.localdate()
        stale_day = today - timedelta(days=10)
        fresh_temp_day = today - timedelta(days=1)
        fresh_humidity_day = today - timedelta(days=2)

        # Shared stale period must not allow unaligned fresh observations to look READY.
        self._add_obs("AIR_TEMPERATURE", Decimal("31.0"), "degree_celsius", stale_day)
        self._add_obs("RELATIVE_HUMIDITY", Decimal("58.0"), "percent", stale_day)
        self._add_obs("AIR_TEMPERATURE", Decimal("33.0"), "degree_celsius", fresh_temp_day)
        self._add_obs("RELATIVE_HUMIDITY", Decimal("62.0"), "percent", fresh_humidity_day)

        readiness = compute_area_readiness(self.area)

        self.assertFalse(readiness["is_assessment_ready"])
        self.assertEqual(readiness["readiness_status"], "NOT_READY")
        self.assertTrue(
            any("do not align" in reason for reason in readiness["readiness_reasons"])
        )

    def test_not_ready_when_one_required_indicator_has_no_fresh_observation(self):
        today = timezone.localdate()
        fresh_day = today - timedelta(days=1)
        stale_day = today - timedelta(days=10)

        self._add_obs("AIR_TEMPERATURE", Decimal("32.0"), "degree_celsius", fresh_day)
        self._add_obs("RELATIVE_HUMIDITY", Decimal("60.0"), "percent", stale_day)

        readiness = compute_area_readiness(self.area)

        self.assertFalse(readiness["is_assessment_ready"])
        self.assertEqual(readiness["readiness_status"], "NOT_READY")
        self.assertEqual(readiness["missing_indicators"], ["RELATIVE_HUMIDITY"])

    def test_not_ready_when_observations_are_invalid(self):
        day = timezone.localdate() - timedelta(days=1)
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("32.0"),
            "degree_celsius",
            day,
            quality_status="INVALID",
        )
        self._add_obs("RELATIVE_HUMIDITY", Decimal("60.0"), "percent", day)

        readiness = compute_area_readiness(self.area)

        self.assertFalse(readiness["is_assessment_ready"])
        self.assertEqual(readiness["readiness_status"], "NOT_READY")
        self.assertEqual(readiness["missing_indicators"], ["AIR_TEMPERATURE"])

    def _create_area(self, city_name, *, city_status="ACTIVE", area_name="Coverage area"):
        city = City.objects.create(
            name=city_name,
            state_name="Test State",
            country_code="IN",
            status=city_status,
        )
        area = Area.objects.create(
            city=city,
            area_name=area_name,
            area_type="city",
            latitude=Decimal("28.996330"),
            longitude=Decimal("77.706192"),
        )
        return city, area

    def _add_ready_observations(self, area, *, dataset=None):
        if dataset is None:
            dataset = (
                self.dataset
                if self.dataset.spatial_resolution == area.area_type
                else Dataset.objects.create(
                    source=self.source,
                    dataset_name=f"Readiness dataset for area {area.pk}",
                    data_class="derived",
                    spatial_resolution=area.area_type,
                    retrieved_at=timezone.now(),
                    is_active=True,
                )
            )
        day = timezone.localdate() - timedelta(days=1)
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("32.0"),
            "degree_celsius",
            day,
            area=area,
            dataset=dataset,
        )
        self._add_obs(
            "RELATIVE_HUMIDITY",
            Decimal("60.0"),
            "percent",
            day,
            area=area,
            dataset=dataset,
        )

    def _bulk_add_ready_observations(self, area, dataset):
        day = timezone.localdate() - timedelta(days=1)
        IndicatorObservation.objects.bulk_create(
            [
                IndicatorObservation(
                    area=area,
                    dataset=dataset,
                    indicator_code="AIR_TEMPERATURE",
                    period_start=day,
                    period_end=day,
                    raw_value_numeric=Decimal("32.0"),
                    raw_unit="degree_celsius",
                    quality_status="VALID",
                ),
                IndicatorObservation(
                    area=area,
                    dataset=dataset,
                    indicator_code="RELATIVE_HUMIDITY",
                    period_start=day,
                    period_end=day,
                    raw_value_numeric=Decimal("60.0"),
                    raw_unit="percent",
                    quality_status="VALID",
                ),
            ]
        )

    def _city_list(self, **params):
        return self.client.get(reverse("city-list"), params)

    def test_one_ready_area_makes_active_city_eligible(self):
        self._add_ready_observations(self.area)

        response = self._city_list()

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], self.city.pk)
        self.assertEqual(response.data["results"][0]["coverage"]["ready_area_count"], 1)

    def test_multiple_ready_and_mixed_areas_have_correct_city_coverage_counts(self):
        self._add_ready_observations(self.area)
        ready_area = Area.objects.create(
            city=self.city,
            area_name="Second ready area",
            area_type="ward",
            latitude=Decimal("28.900000"),
            longitude=Decimal("77.700000"),
        )
        self._add_ready_observations(ready_area)
        Area.objects.create(
            city=self.city,
            area_name="Not-ready area",
            area_type="ward",
            latitude=Decimal("28.800000"),
            longitude=Decimal("77.600000"),
        )

        response = self._city_list()

        self.assertEqual(response.data["count"], 1)
        self.assertEqual(
            response.data["results"][0]["coverage"],
            {
                "status": "SUPPORTED",
                "ready_area_count": 2,
                "total_area_count": 3,
                "required_indicators": [
                    "AIR_TEMPERATURE",
                    "RELATIVE_HUMIDITY",
                ],
            },
        )

    def test_zero_area_and_no_ready_area_cities_are_excluded(self):
        City.objects.create(
            name="No areas",
            state_name="Test State",
            country_code="IN",
            status="ACTIVE",
        )
        self._create_area("No coverage")

        response = self._city_list()

        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])


class AreaSummaryExportAPITests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="area-export-user",
            password="test-password",
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)
        self.city = City.objects.create(
            name="Meerut",
            state_name="Uttar Pradesh",
            country_code="IN",
            status="ACTIVE",
        )
        self.area = Area.objects.create(
            city=self.city,
            area_name="Meerut City",
            area_type="city",
            latitude=Decimal("28.996330"),
            longitude=Decimal("77.706192"),
        )
        self.source = DataSource.objects.create(
            source_name="Verified Climate Archive",
            owner_name="Public Data Office",
            approval_status="APPROVED",
        )
        self.dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Daily Climate Observations",
            data_class="observed",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        self.day = timezone.localdate() - timedelta(days=1)
        self.url = reverse("area-summary-export", kwargs={"pk": self.area.pk})

    def _add_observation(
        self,
        code,
        value,
        unit,
        day=None,
        *,
        dataset=None,
        quality_status="VALID",
    ):
        day = day or self.day
        return IndicatorObservation.objects.create(
            area=self.area,
            dataset=dataset or self.dataset,
            indicator_code=code,
            period_start=day,
            period_end=day,
            raw_value_numeric=value,
            raw_unit=unit,
            quality_status=quality_status,
        )

    def _add_ready_observations(self):
        self._add_observation("AIR_TEMPERATURE", Decimal("32"), "degree_celsius")
        self._add_observation("RELATIVE_HUMIDITY", Decimal("60"), "percent")

    def test_csv_export_includes_area_readiness_coverage_and_provenance(self):
        self._add_ready_observations()
        Area.objects.create(city=self.city, area_name="Unready Ward", area_type="ward")
        self.assertTrue(
            Area.objects.filter(pk=self.area.pk, city__status="ACTIVE").exists()
        )

        response = self.client.get(self.url, {"format": "csv"})

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn("heatshield-area-", response["Content-Disposition"])
        content = response.content.decode("utf-8")
        self.assertIn(f"Area ID,{self.area.pk}", content)
        self.assertIn("Meerut City", content)
        self.assertIn("Meerut, Uttar Pradesh (IN)", content)
        self.assertIn("Coordinates,\"28.996330, 77.706192\"", content)
        self.assertIn("Latest Observation Period,", content)
        self.assertIn("Available Required Indicators,", content)
        self.assertIn("Assessment Readiness,READY", content)
        self.assertIn("1 ready / 2 configured areas", content)
        self.assertIn("AIR_TEMPERATURE,Available", content)
        self.assertIn("RELATIVE_HUMIDITY,Available", content)
        self.assertIn("Verified Climate Archive", content)
        self.assertIn("Daily Climate Observations", content)
        self.assertIn("observed", content)
        self.assertIn("Assessment readiness is not a heat-risk score.", content)
        self.assertNotIn("Risk Category", content)
        self.assertNotIn("Vulnerability Score", content)

    def test_html_export_includes_readiness_and_escaped_provenance(self):
        self._add_ready_observations()
        self.source.source_name = "<script>alert('source')</script>"
        self.source.save()

        response = self.client.get(self.url, {"format": "html"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/html; charset=utf-8")
        self.assertIn("heatshield-area-", response["Content-Disposition"])
        content = response.content.decode("utf-8")
        self.assertIn("HeatShield AI Area Summary", content)
        self.assertIn("Meerut City", content)
        self.assertIn("READY", content)
        self.assertIn("Daily Climate Observations", content)
        self.assertIn("&lt;script&gt;alert(&#x27;source&#x27;)&lt;/script&gt;", content)
        self.assertNotIn("<script>alert('source')</script>", content)

    def test_missing_stale_invalid_and_illustrative_rows_are_explicitly_labelled(self):
        stale_day = timezone.localdate() - timedelta(days=12)
        self._add_observation(
            "AIR_TEMPERATURE",
            Decimal("32"),
            "degree_celsius",
            stale_day,
        )
        invalid_dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Quality Review Dataset",
            data_class="derived",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        self._add_observation(
            "RELATIVE_HUMIDITY",
            Decimal("60"),
            "percent",
            dataset=invalid_dataset,
            quality_status="INVALID",
        )
        illustrative_dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Illustrative Demo",
            data_class="illustrative",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        self._add_observation(
            "AIR_TEMPERATURE",
            Decimal("39"),
            "degree_celsius",
            dataset=illustrative_dataset,
        )

        response = self.client.get(self.url, {"format": "csv"})
        content = response.content.decode("utf-8")

        self.assertEqual(response.status_code, 200)
        self.assertIn("Assessment Readiness,NOT_READY", content)
        self.assertIn("AIR_TEMPERATURE", content)
        self.assertIn("Missing Required Indicators", content)
        self.assertIn('"AIR_TEMPERATURE, RELATIVE_HUMIDITY"', content)
        self.assertIn("STALE", content)
        self.assertIn("INVALID", content)
        self.assertIn("ILLUSTRATIVE_NOT_USED", content)
        self.assertIn("Illustrative Demo", content)
        self.assertIn("not observed weather", content)
        self.assertNotIn("Risk Category", content)

    def test_anonymous_export_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 401)

    def test_area_in_inactive_city_and_nonexistent_area_return_not_found(self):
        inactive_city = City.objects.create(
            name="Inactive City",
            state_name="Test State",
            country_code="IN",
            status="INACTIVE",
        )
        inactive_area = Area.objects.create(
            city=inactive_city,
            area_name="Hidden Area",
            area_type="city",
        )

        inactive_response = self.client.get(
            reverse("area-summary-export", kwargs={"pk": inactive_area.pk})
        )
        missing_response = self.client.get(
            reverse("area-summary-export", kwargs={"pk": 999999})
        )

        self.assertEqual(inactive_response.status_code, 404)
        self.assertEqual(inactive_response.data["error"]["code"], "AREA_NOT_FOUND")
        self.assertEqual(missing_response.status_code, 404)
        self.assertEqual(missing_response.data["error"]["code"], "AREA_NOT_FOUND")

    def test_invalid_export_format_returns_bad_request(self):
        response = self.client.get(self.url, {"format": "pdf"})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "INVALID_EXPORT_FORMAT")

    def test_csv_export_neutralizes_spreadsheet_formulas_in_text(self):
        self.area.area_name = "=HYPERLINK(\"https://example.invalid\",\"area\")"
        self.area.save()

        response = self.client.get(self.url, {"format": "csv"})

        self.assertEqual(response.status_code, 200)
        self.assertIn(
            "'=HYPERLINK",
            response.content.decode("utf-8"),
        )

    def test_area_summary_uses_three_database_queries(self):
        self._add_ready_observations()

        with self.assertNumQueries(3):
            response = self.client.get(self.url, {"format": "csv"})

        self.assertEqual(response.status_code, 200)


class AreaReadinessTests(AreaReadinessTests):
    def test_inactive_city_is_excluded_even_when_its_area_is_ready(self):
        _, area = self._create_area("Inactive ready", city_status="INACTIVE")
        self._add_ready_observations(area)

        response = self._city_list()

        self.assertEqual(response.data["count"], 0)

    def test_stale_missing_invalid_misaligned_and_out_of_bounds_data_do_not_qualify(self):
        stale_city, stale_area = self._create_area("Stale")
        stale_day = timezone.localdate() - timedelta(days=10)
        self._add_obs(
            "AIR_TEMPERATURE", Decimal("32"), "degree_celsius", stale_day, area=stale_area
        )
        self._add_obs(
            "RELATIVE_HUMIDITY", Decimal("60"), "percent", stale_day, area=stale_area
        )

        missing_city, missing_area = self._create_area("Missing")
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("32"),
            "degree_celsius",
            timezone.localdate() - timedelta(days=1),
            area=missing_area,
        )

        invalid_city, invalid_area = self._create_area("Invalid")
        valid_day = timezone.localdate() - timedelta(days=1)
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("32"),
            "degree_celsius",
            valid_day,
            area=invalid_area,
            quality_status="INVALID",
        )
        self._add_obs(
            "RELATIVE_HUMIDITY",
            Decimal("60"),
            "percent",
            valid_day,
            area=invalid_area,
        )

        misaligned_city, misaligned_area = self._create_area("Misaligned")
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("32"),
            "degree_celsius",
            valid_day,
            area=misaligned_area,
        )
        self._add_obs(
            "RELATIVE_HUMIDITY",
            Decimal("60"),
            "percent",
            valid_day - timedelta(days=1),
            area=misaligned_area,
        )

        out_of_bounds_city, out_of_bounds_area = self._create_area("Out of bounds")
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("20"),
            "degree_celsius",
            valid_day,
            area=out_of_bounds_area,
        )
        self._add_obs(
            "RELATIVE_HUMIDITY",
            Decimal("60"),
            "percent",
            valid_day,
            area=out_of_bounds_area,
        )

        response = self._city_list()

        self.assertEqual(response.data["count"], 0)
        returned_ids = {city["id"] for city in response.data["results"]}
        self.assertFalse(
            returned_ids
            & {
                stale_city.pk,
                missing_city.pk,
                invalid_city.pk,
                misaligned_city.pk,
                out_of_bounds_city.pk,
            }
        )

    def test_inactive_dataset_unapproved_source_and_illustrative_data_do_not_qualify(self):
        inactive_city, inactive_area = self._create_area("Inactive dataset")
        inactive_dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Inactive dataset for coverage",
            data_class="derived",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=False,
        )
        self._bulk_add_ready_observations(inactive_area, inactive_dataset)

        unapproved_city, unapproved_area = self._create_area("Unapproved source")
        unapproved_source = DataSource.objects.create(
            source_name="Source later unapproved",
            owner_name="Test owner",
            approval_status="APPROVED",
        )
        unapproved_dataset = Dataset.objects.create(
            source=unapproved_source,
            dataset_name="Dataset later unapproved",
            data_class="derived",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        unapproved_source.approval_status = "PENDING"
        unapproved_source.save()
        self._bulk_add_ready_observations(unapproved_area, unapproved_dataset)

        illustrative_city, illustrative_area = self._create_area("Illustrative")
        illustrative_dataset = Dataset.objects.create(
            source=self.source,
            dataset_name="Illustrative coverage dataset",
            data_class="illustrative",
            spatial_resolution="city",
            retrieved_at=timezone.now(),
            is_active=True,
        )
        self._add_ready_observations(illustrative_area, dataset=illustrative_dataset)

        response = self._city_list()

        self.assertEqual(response.data["count"], 0)
        returned_ids = {city["id"] for city in response.data["results"]}
        self.assertFalse(
            returned_ids
            & {inactive_city.pk, unapproved_city.pk, illustrative_city.pk}
        )

    def test_indicators_split_across_areas_do_not_qualify_a_city(self):
        temperature_area = self.area
        humidity_area = Area.objects.create(
            city=self.city,
            area_name="Humidity only",
            area_type="ward",
            latitude=Decimal("28.900000"),
            longitude=Decimal("77.700000"),
        )
        day = timezone.localdate() - timedelta(days=1)
        self._add_obs(
            "AIR_TEMPERATURE",
            Decimal("32"),
            "degree_celsius",
            day,
            area=temperature_area,
        )
        self._add_obs(
            "RELATIVE_HUMIDITY",
            Decimal("60"),
            "percent",
            day,
            area=humidity_area,
            dataset=Dataset.objects.create(
                source=self.source,
                dataset_name=f"Humidity dataset for area {humidity_area.pk}",
                data_class="derived",
                spatial_resolution=humidity_area.area_type,
                retrieved_at=timezone.now(),
                is_active=True,
            ),
        )

        response = self._city_list()

        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_pagination_counts_only_supported_cities_and_links_filtered_pages(self):
        ready_cities = []
        for name in ("Alpha ready", "Charlie ready", "Echo ready"):
            city, area = self._create_area(name)
            self._add_ready_observations(area)
            ready_cities.append(city)
        self._create_area("Bravo unready")
        self._create_area("Delta unready")

        first = self._city_list(page=1, page_size=1)
        second = self._city_list(page=2, page_size=1)
        last = self._city_list(page=3, page_size=1)

        self.assertEqual(first.data["count"], 3)
        self.assertEqual([first.data["results"][0]["name"], second.data["results"][0]["name"], last.data["results"][0]["name"]], ["Alpha ready", "Charlie ready", "Echo ready"])
        self.assertIsNone(first.data["previous"])
        self.assertIsNotNone(first.data["next"])
        self.assertIsNotNone(second.data["previous"])
        self.assertIsNotNone(second.data["next"])
        self.assertIsNotNone(last.data["previous"])
        self.assertIsNone(last.data["next"])

    def test_unready_city_areas_remain_available_from_area_diagnostics(self):
        response = self._city_list()
        diagnostics = self.client.get(reverse("area-list"))

        self.assertEqual(response.data["count"], 0)
        self.assertEqual(diagnostics.data["count"], 1)
        self.assertEqual(diagnostics.data["results"][0]["id"], self.area.pk)
        self.assertEqual(
            diagnostics.data["results"][0]["readiness_status"],
            "NOT_READY",
        )

    def test_city_list_query_count_does_not_grow_with_area_count(self):
        self._add_ready_observations(self.area)
        with self.assertNumQueries(3):
            small_response = self._city_list()
        self.assertEqual(small_response.data["count"], 1)

        for index in range(12):
            area = Area.objects.create(
                city=self.city,
                area_name=f"Prefetched area {index}",
                area_type="ward",
                latitude=Decimal("28.900000"),
                longitude=Decimal("77.700000"),
            )
            self._add_ready_observations(area)

        with self.assertNumQueries(3):
            large_response = self._city_list()
        self.assertEqual(large_response.data["results"][0]["coverage"]["ready_area_count"], 13)
