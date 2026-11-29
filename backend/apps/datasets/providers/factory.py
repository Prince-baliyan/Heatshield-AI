import os

from django.conf import settings

from .base import WeatherDataProvider
from .demo import DemoWeatherProvider
from .open_meteo import OpenMeteoProvider


def demo_mode_is_allowed() -> bool:
    environment = getattr(settings, "HEATSHIELD_ENVIRONMENT", "development")
    return (
        bool(getattr(settings, "DEMO_MODE_ENABLED", False))
        and str(environment).strip().lower() != "production"
    )


def get_weather_provider(
    provider_name: str | None = None,
) -> WeatherDataProvider:
    """Return the configured weather data provider."""

    selected_provider = (
        provider_name or os.getenv("WEATHER_DATA_PROVIDER", "open_meteo")
    ).strip().lower()

    if selected_provider == "demo":
        if not demo_mode_is_allowed():
            raise ValueError(
                "Illustrative demo mode is disabled outside an explicitly "
                "configured development or test environment."
            )
        return DemoWeatherProvider()

    if selected_provider == "open_meteo":
        if (
            str(getattr(settings, "HEATSHIELD_ENVIRONMENT", "development"))
            .strip()
            .lower()
            == "production"
        ):
            raise ValueError(
                "The non-commercial Open-Meteo endpoint is not available in "
                "the production environment."
            )
        return OpenMeteoProvider()

    if selected_provider == "imd":
        raise ValueError(
            "The IMD weather provider is not implemented; "
            "configure an approved real weather data source instead."
        )

    raise ValueError(
        f"Unsupported weather provider: {selected_provider}"
    )
