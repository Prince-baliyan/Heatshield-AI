"""Isolated synthetic fixture management for Part 6 browser E2E testing.

Strictly operates only on the dedicated ``heatshield_ai_e2e`` database and
verifies ``SELECT DATABASE()`` before reading or writing any records.

Retention policy: ``cleanup`` removes only synthetic ``IndicatorObservation``,
``Dataset``, ``DataSource``, and ``P6_CRUD_`` ``RecommendationRule`` records
created for the specified run tag. E2E user accounts (``p6_student_a``,
``p6_student_b``, ``p6_admin``, registered ``p6reg_*`` users) and historical
``AssessmentRun`` records (linked via ``on_delete=PROTECT``) are deliberately
retained and never deleted.
"""

import argparse
from datetime import timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
if os.environ.get("DATABASE_NAME") != "heatshield_ai_e2e":
    raise SystemExit(
        "Refusing to run: DATABASE_NAME must be explicitly set to 'heatshield_ai_e2e'."
    )

import django

django.setup()

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType
from django.db import connection, transaction
from django.utils import timezone

from apps.assessments.models import AssessmentRun, RecommendationRule
from apps.cities.models import Area, City
from apps.datasets.models import DataSource, Dataset
from apps.indicators.models import IndicatorObservation


EXPECTED_DB = "heatshield_ai_e2e"
STUDENT_GROUP_NAME = "Student"
DEFAULT_TEST_PASSWORD = os.environ.get(
    "P6_TEST_PASSWORD", "HeatShield-P6-Synthetic-2026!"
)
SYNTHETIC_PREFIX = "P6 Synthetic"
CRUD_PREFIX = "P6 CRUD"


def assert_e2e_database():
    configured_name = settings.DATABASES["default"].get("NAME")
    if configured_name != EXPECTED_DB:
        raise RuntimeError(
            f"Expected settings DB {EXPECTED_DB!r}, got {configured_name!r}."
        )
    with connection.cursor() as cursor:
        cursor.execute("SELECT DATABASE()")
        active_db = cursor.fetchone()[0]
    if active_db != EXPECTED_DB:
        raise RuntimeError(
            f"SELECT DATABASE() returned {active_db!r}; expected {EXPECTED_DB!r}."
        )
    return active_db


def collect_counts():
    User = get_user_model()
    return {
        "database": assert_e2e_database(),
        "users": User.objects.count(),
        "data_sources": DataSource.objects.count(),
        "datasets": Dataset.objects.count(),
        "observations": IndicatorObservation.objects.count(),
        "assessment_runs": AssessmentRun.objects.count(),
        "recommendation_rules": RecommendationRule.objects.count(),
        "active_recommendation_rules": RecommendationRule.objects.filter(
            is_active=True
        ).count(),
        "cities": City.objects.count(),
        "areas": Area.objects.count(),
    }


def ensure_e2e_users():
    assert_e2e_database()
    User = get_user_model()
    student_group, _ = Group.objects.get_or_create(name=STUDENT_GROUP_NAME)

    user_specs = (
        ("p6_student_a", "p6_student_a@e2e.invalid", False),
        ("p6_student_b", "p6_student_b@e2e.invalid", False),
        ("p6_admin", "p6_admin@e2e.invalid", True),
    )

    user_ids = {}
    with transaction.atomic():
        for username, email, is_staff in user_specs:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={
                    "email": email,
                    "is_staff": is_staff,
                    "is_superuser": False,
                    "is_active": True,
                },
            )
            if created:
                user.set_password(DEFAULT_TEST_PASSWORD)
                user.save()
            else:
                if user.is_staff != is_staff or not user.is_active:
                    user.is_staff = is_staff
                    user.is_active = True
                    user.save(update_fields=["is_staff", "is_active"])
                user.set_password(DEFAULT_TEST_PASSWORD)
                user.save(update_fields=["password"])

            if is_staff:
                rule_ct = ContentType.objects.get_for_model(RecommendationRule)
                rule_perms = Permission.objects.filter(content_type=rule_ct)
                user.user_permissions.add(*rule_perms)
            else:
                user.groups.add(student_group)

            user_ids[username] = user.pk
    return user_ids


def setup_fixtures(run_tag):
    assert_e2e_database()
    user_ids = ensure_e2e_users()

    area = (
        Area.objects.select_related("city")
        .filter(area_name="Meerut City", city__name="Meerut", city__status="ACTIVE")
        .first()
    )
    if area is None:
        raise RuntimeError("Required baseline area 'Meerut City' not found in E2E DB.")

    today = timezone.localdate()
    obs_date = today - timedelta(days=2)
    source_name = f"{SYNTHETIC_PREFIX} Weather Source [{run_tag}]"
    dataset_name = f"{SYNTHETIC_PREFIX} City Weather Dataset [{run_tag}]"

    with transaction.atomic():
        source = DataSource.objects.create(
            source_name=source_name,
            owner_name="HeatShield E2E Test Harness",
            official_url="https://example.invalid/heatshield-e2e-synthetic-source",
            licence_terms="Synthetic E2E fixture only; not observed environmental data.",
            approval_status="APPROVED",
        )
        dataset = Dataset.objects.create(
            source=source,
            dataset_name=dataset_name,
            data_class="observed",
            spatial_resolution="city",
            published_at=obs_date,
            coverage_start=obs_date - timedelta(days=5),
            coverage_end=obs_date,
            retrieved_at=timezone.now(),
            transformation_notes=(
                f"Part 6 synthetic fixture ({run_tag}) for historical assessment testing."
            ),
            is_active=True,
        )
        temp_obs = IndicatorObservation.objects.create(
            area=area,
            dataset=dataset,
            indicator_code="AIR_TEMPERATURE",
            period_start=obs_date,
            period_end=obs_date,
            raw_value_numeric=Decimal("38.500000"),
            raw_unit="degree_celsius",
            quality_status="VALID",
            notes=f"Synthetic E2E observation ({run_tag}) within provisional bounds [25, 45].",
        )
        hum_obs = IndicatorObservation.objects.create(
            area=area,
            dataset=dataset,
            indicator_code="RELATIVE_HUMIDITY",
            period_start=obs_date,
            period_end=obs_date,
            raw_value_numeric=Decimal("66.000000"),
            raw_unit="percent",
            quality_status="VALID",
            notes=f"Synthetic E2E observation ({run_tag}) within provisional bounds [30, 90].",
        )

    return {
        "database": EXPECTED_DB,
        "run_tag": run_tag,
        "area_id": area.pk,
        "area_name": area.area_name,
        "city_name": area.city.name,
        "observation_date": obs_date.isoformat(),
        "user_ids": user_ids,
        "source_id": source.pk,
        "source_name": source.source_name,
        "dataset_id": dataset.pk,
        "dataset_name": dataset.dataset_name,
        "observation_ids": [temp_obs.pk, hum_obs.pk],
    }


def cleanup_fixtures(run_tag=None):
    assert_e2e_database()
    if run_tag:
        obs_filter = {"dataset__dataset_name__contains": f"[{run_tag}]"}
        ds_filter = {"dataset_name__contains": f"[{run_tag}]"}
        src_filter = {"source_name__contains": f"[{run_tag}]"}
        rule_filter = {"rule_code__contains": run_tag}
    else:
        obs_filter = {}
        ds_filter = {}
        src_filter = {}
        rule_filter = {}

    deleted = {
        "observations": 0,
        "datasets": 0,
        "data_sources": 0,
        "recommendation_rules": 0,
    }

    with transaction.atomic():
        if run_tag:
            obs_qs = IndicatorObservation.objects.filter(
                dataset__source__source_name__startswith=SYNTHETIC_PREFIX,
                **obs_filter,
            ) | IndicatorObservation.objects.filter(
                dataset__source__source_name__startswith=CRUD_PREFIX,
                **obs_filter,
            )
        else:
            obs_qs = IndicatorObservation.objects.filter(
                dataset__source__source_name__startswith=SYNTHETIC_PREFIX
            ) | IndicatorObservation.objects.filter(
                dataset__source__source_name__startswith=CRUD_PREFIX
            )
        obs_count, _ = obs_qs.distinct().delete()
        deleted["observations"] = obs_count

        if run_tag:
            ds_qs = Dataset.objects.filter(
                source__source_name__startswith=SYNTHETIC_PREFIX,
                **ds_filter,
            ) | Dataset.objects.filter(
                source__source_name__startswith=CRUD_PREFIX,
                **ds_filter,
            )
        else:
            ds_qs = Dataset.objects.filter(
                source__source_name__startswith=SYNTHETIC_PREFIX
            ) | Dataset.objects.filter(
                source__source_name__startswith=CRUD_PREFIX
            )
        ds_count, _ = ds_qs.distinct().delete()
        deleted["datasets"] = ds_count

        if run_tag:
            src_qs = DataSource.objects.filter(
                source_name__startswith=SYNTHETIC_PREFIX,
                **src_filter,
            ) | DataSource.objects.filter(
                source_name__startswith=CRUD_PREFIX,
                **src_filter,
            )
        else:
            src_qs = DataSource.objects.filter(
                source_name__startswith=SYNTHETIC_PREFIX
            ) | DataSource.objects.filter(
                source_name__startswith=CRUD_PREFIX
            )
        src_count, _ = src_qs.distinct().delete()
        deleted["data_sources"] = src_count

        rule_qs = RecommendationRule.objects.filter(
            rule_code__startswith="P6_CRUD_",
            **rule_filter,
        )
        rule_count, _ = rule_qs.delete()
        deleted["recommendation_rules"] = rule_count

    return {
        "database": EXPECTED_DB,
        "run_tag": run_tag,
        "deleted": deleted,
        "post_cleanup_counts": collect_counts(),
    }


def main():
    parser = argparse.ArgumentParser(description="Part 6 E2E fixture helper")
    parser.add_argument(
        "action",
        choices=("preflight", "setup", "cleanup"),
    )
    parser.add_argument("--run-tag", default=None)
    args = parser.parse_args()

    if args.action == "preflight":
        print(json.dumps(collect_counts(), indent=2))
    elif args.action == "setup":
        if not args.run_tag:
            raise SystemExit("--run-tag is required for setup.")
        print(json.dumps(setup_fixtures(args.run_tag), indent=2))
    elif args.action == "cleanup":
        print(json.dumps(cleanup_fixtures(args.run_tag), indent=2))


if __name__ == "__main__":
    main()
