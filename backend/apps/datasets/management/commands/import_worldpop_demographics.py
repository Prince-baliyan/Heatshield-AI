from django.core.management.base import BaseCommand, CommandError

from apps.datasets.services.worldpop_import import (
    WorldPopImportError,
    import_worldpop_district_demographics,
)


class Command(BaseCommand):
    help = (
        "Fetch and persist WorldPop Global2 R2025A (v3 /agesex) population, density, "
        "and age-vulnerability estimates for the 75 Uttar Pradesh ADM2 district polygons."
    )

    def add_arguments(self, parser):
        parser.add_argument("--year", type=int, default=2025)
        parser.add_argument("--max-workers", type=int, default=4)
        parser.add_argument("--cache-days", type=int, default=30)
        parser.add_argument("--force", action="store_true")
        parser.add_argument(
            "--district",
            action="append",
            dest="districts",
            help="Optional district name filter (repeatable).",
        )

    def handle(self, *args, **options):
        try:
            summary = import_worldpop_district_demographics(
                year=options["year"],
                district_names=options["districts"],
                force=options["force"],
                cache_days=options["cache_days"],
                max_workers=options["max_workers"],
            )
        except WorldPopImportError as error:
            raise CommandError(f"{error.code}: {error}") from error
        self.stdout.write(str(summary))
