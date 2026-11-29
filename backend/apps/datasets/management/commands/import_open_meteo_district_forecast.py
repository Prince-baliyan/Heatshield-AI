from django.core.management.base import BaseCommand, CommandError

from apps.datasets.services.open_meteo_district import (
    DistrictForecastImportError,
    import_open_meteo_district_forecast,
)


class Command(BaseCommand):
    help = (
        "Fetch Open-Meteo hourly grid forecasts across interior sample points "
        "for Uttar Pradesh ADM2 district polygons and persist spatial means."
    )

    def add_arguments(self, parser):
        parser.add_argument("--forecast-days", type=int, default=2)
        parser.add_argument(
            "--district",
            action="append",
            dest="districts",
            help="Optional district name filter (repeatable).",
        )

    def handle(self, *args, **options):
        try:
            summary = import_open_meteo_district_forecast(
                district_names=options["districts"],
                forecast_days=options["forecast_days"],
            )
        except DistrictForecastImportError as error:
            raise CommandError(f"{error.code}: {error}") from error
        self.stdout.write(str(summary))
