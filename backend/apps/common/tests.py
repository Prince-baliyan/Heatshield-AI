import os
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, TestCase

from config.settings import _parse_non_negative_int_env


class HealthEndpointTests(TestCase):
    def test_health_endpoint_returns_service_payload(self):
        response = self.client.get("/api/v1/health/")
        self.assertIn(response.status_code, (200, 503))
        self.assertIn("service", response.json())
        self.assertIn("database", response.json())


class SettingsConfigurationTests(SimpleTestCase):
    def test_static_root_is_configured_under_base_dir(self):
        self.assertEqual(
            Path(settings.STATIC_ROOT),
            Path(settings.BASE_DIR) / "staticfiles",
        )
        self.assertEqual(settings.STATIC_URL, "/static/")

    def test_parse_non_negative_int_env_valid_values(self):
        with patch.dict(
            os.environ,
            {
                "HISTORICAL_OBSERVATION_MAX_AGE_DAYS": "0",
                "DJANGO_SECURE_HSTS_SECONDS": "31536000",
            },
        ):
            self.assertEqual(
                _parse_non_negative_int_env("HISTORICAL_OBSERVATION_MAX_AGE_DAYS", "365"),
                0,
            )
            self.assertEqual(
                _parse_non_negative_int_env("DJANGO_SECURE_HSTS_SECONDS", "0"),
                31536000,
            )

    def test_parse_non_negative_int_env_rejects_non_integer_and_negative(self):
        for var_name in (
            "MAX_OBSERVATION_AGE_DAYS",
            "HISTORICAL_OBSERVATION_MAX_AGE_DAYS",
            "DJANGO_SECURE_HSTS_SECONDS",
        ):
            for bad_value in ("not-an-int", "-1", "3.5"):
                with self.subTest(var_name=var_name, bad_value=bad_value):
                    with patch.dict(os.environ, {var_name: bad_value}):
                        with self.assertRaises(ImproperlyConfigured):
                            _parse_non_negative_int_env(var_name, "0")
