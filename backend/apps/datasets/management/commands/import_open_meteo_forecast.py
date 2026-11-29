from django.core.management.base import BaseCommand, CommandError

from apps.datasets.services.open_meteo_forecast import (
    OpenMeteoForecastImportError,
    import_open_meteo_forecast,
)


class Command(BaseCommand):
    help = (
        "Fetch and persist Open-Meteo hourly forecasts separately from "
        "observed or historical indicator observations."
    )

    def add_arguments(self, parser):
        parser.add_argument("--area-id", type=int, required=True)
        parser.add_argument("--source-id", type=int)
        parser.add_argument("--latitude", type=float)
        parser.add_argument("--longitude", type=float)
        parser.add_argument("--timezone", default="Asia/Kolkata")
        parser.add_argument("--forecast-days", type=int, default=7)

    def handle(self, *args, **options):
        try:
            result = import_open_meteo_forecast(
                area_id=options["area_id"],
                source_id=options["source_id"],
                latitude=options["latitude"],
                longitude=options["longitude"],
                timezone_name=options["timezone"],
                forecast_days=options["forecast_days"],
            )
        except OpenMeteoForecastImportError as error:
            raise CommandError(f"{error.code}: {error}") from error
        self.stdout.write(str(result))
