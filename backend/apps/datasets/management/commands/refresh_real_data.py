from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.cities.models import Area
from apps.datasets.models import DataIngestionRun
from apps.datasets.services.open_meteo_forecast import (
    OpenMeteoForecastImportError,
    import_open_meteo_forecast,
)
from apps.datasets.services.worldpop_import import (
    WorldPopImportError,
    import_worldpop_district_demographics,
)


class Command(BaseCommand):
    help = (
        "Refresh persisted Open-Meteo forecast data for active city areas "
        "only outside production and only when the refresh interval has elapsed."
    )

    def add_arguments(self, parser):
        parser.add_argument("--area-id", type=int)
        parser.add_argument(
            "--force",
            action="store_true",
            help="Ignore the configured refresh interval.",
        )
        parser.add_argument(
            "--include-demographics",
            action="store_true",
            help="Also refresh cached WorldPop Global2 R2025A district demographics.",
        )

    def handle(self, *args, **options):
        environment = getattr(settings, "HEATSHIELD_ENVIRONMENT", "development")
        if str(environment).strip().lower() == "production":
            raise CommandError(
                "Real-data refresh is blocked in production until a "
                "commercial/approved provider entitlement is configured."
            )

        areas = Area.objects.select_related("city").filter(
            city__status="ACTIVE",
            area_type="city",
        ).exclude(latitude=None).exclude(longitude=None)
        if options["area_id"]:
            areas = areas.filter(pk=options["area_id"])

        refresh_minutes = getattr(settings, "DATA_REFRESH_MINUTES", 60)
        now = timezone.now()
        results = []
        for area in areas:
            latest = (
                DataIngestionRun.objects.filter(
                    area=area,
                    operation="forecast",
                    status__in=("SUCCEEDED", "PARTIAL"),
                    completed_at__isnull=False,
                )
                .order_by("-completed_at")
                .first()
            )
            due = (
                options["force"]
                or latest is None
                or latest.completed_at <= now - timedelta(minutes=refresh_minutes)
            )
            if not due:
                results.append({
                    "area_id": area.pk,
                    "area": area.area_name,
                    "status": "SKIPPED_RECENT",
                    "next_refresh_at": (
                        latest.completed_at + timedelta(minutes=refresh_minutes)
                    ).isoformat(),
                })
                continue
            try:
                result = import_open_meteo_forecast(area_id=area.pk)
                results.append({
                    "area_id": area.pk,
                    "area": area.area_name,
                    "status": result["status"],
                    "records_created": result["records_created"],
                })
            except OpenMeteoForecastImportError as error:
                results.append({
                    "area_id": area.pk,
                    "area": area.area_name,
                    "status": "FAILED",
                    "error_code": error.code,
                    "message": str(error),
                })

        payload = {"results": results}
        if options["include_demographics"]:
            try:
                payload["demographics"] = import_worldpop_district_demographics(
                    force=options["force"],
                )
            except WorldPopImportError as error:
                payload["demographics"] = {
                    "status": "FAILED",
                    "error_code": error.code,
                    "message": str(error),
                }
        self.stdout.write(str(payload))
