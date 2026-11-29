import csv
from decimal import Decimal, InvalidOperation

from django.db.models import Prefetch
from django.http import HttpResponse
from django.template.loader import render_to_string
from django.utils import timezone
from rest_framework import status
from rest_framework.authentication import BasicAuthentication, SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.indicators.models import IndicatorObservation

from .models import Area, City
from .readiness import (
    REQUIRED_INDICATORS,
    REQUIRED_UNITS,
    compute_area_readiness,
    dataset_is_readiness_eligible,
)
from .serializers import AreaSerializer, CitySerializer


def _area_queryset():
    return Area.objects.select_related("city").prefetch_related(
        Prefetch(
            "indicator_observations",
            queryset=IndicatorObservation.objects.select_related(
                "dataset",
                "dataset__source",
            ),
            to_attr="_readiness_rows",
        )
    )


def _error(code, message, http_status, details=None):
    error = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return Response({"error": error}, status=http_status)


class CityAreaPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class CityListView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = (
            City.objects.filter(status="ACTIVE")
            .prefetch_related(
                Prefetch(
                    "areas",
                    queryset=_area_queryset().order_by("pk"),
                    to_attr="_coverage_areas",
                )
            )
            .order_by("country_code", "state_name", "name")
        )
        supported_cities = []
        for city in queryset:
            area_readiness = [
                compute_area_readiness(area)
                for area in city._coverage_areas
            ]
            ready_area_count = sum(
                readiness["assessment_ready"] for readiness in area_readiness
            )
            total_area_count = len(area_readiness)
            if not ready_area_count:
                continue
            city.coverage_summary = {
                "status": "SUPPORTED",
                "ready_area_count": ready_area_count,
                "total_area_count": total_area_count,
                "required_indicators": list(REQUIRED_INDICATORS),
            }
            supported_cities.append(city)

        paginator = CityAreaPagination()
        page = paginator.paginate_queryset(supported_cities, request, view=self)
        serializer = CitySerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class AreaListView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        city_id = request.query_params.get("city_id")
        queryset = (
            _area_queryset()
            .filter(city__status="ACTIVE")
            .order_by("city", "area_name")
        )

        if city_id is not None:
            if not city_id.isdecimal() or int(city_id) < 1:
                return _error(
                    "INVALID_CITY_ID",
                    "city_id must be a positive integer.",
                    status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(city_id=int(city_id))

        paginator = CityAreaPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = AreaSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class CityAreaListView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, city_id):
        city = City.objects.filter(pk=city_id, status="ACTIVE").first()
        if city is None:
            return _error(
                "CITY_NOT_FOUND",
                "The requested city does not exist.",
                status.HTTP_404_NOT_FOUND,
            )

        queryset = _area_queryset().filter(city=city).order_by("area_name")
        paginator = CityAreaPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = AreaSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)


class AreaDetailView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, pk):
        area = _area_queryset().filter(pk=pk, city__status="ACTIVE").first()
        if area is None:
            return _error(
                "AREA_NOT_FOUND",
                "The requested area does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        serializer = AreaSerializer(area)
        return Response(serializer.data)


class AreaSummaryExportView(APIView):
    authentication_classes = (BasicAuthentication, SessionAuthentication)
    permission_classes = (IsAuthenticated,)

    def perform_content_negotiation(self, request, force=False):
        from rest_framework.renderers import JSONRenderer

        return JSONRenderer(), "application/json"

    @staticmethod
    def _csv_safe_cell(value):
        if value is None:
            return ""
        if isinstance(value, (int, float, Decimal)):
            return value
        text = str(value)
        stripped = text.lstrip()
        if stripped and stripped[0] in ("=", "+", "-", "@", "\t", "\r"):
            try:
                parsed = Decimal(stripped)
                if parsed.is_finite():
                    return text
            except (InvalidOperation, ValueError):
                pass
            return f"'{text}"
        return text

    @staticmethod
    def _observation_status(observation, today, max_age_days):
        dataset = observation.dataset
        if dataset.data_class == "illustrative":
            return "ILLUSTRATIVE_NOT_USED"
        if not dataset_is_readiness_eligible(observation):
            return "NOT_ELIGIBLE"
        if (
            observation.quality_status != "VALID"
            or observation.raw_value_numeric is None
            or observation.raw_unit != REQUIRED_UNITS[observation.indicator_code]
        ):
            return "INVALID"
        if observation.period_end > today:
            return "FUTURE"
        if (today - observation.period_end).days > max_age_days:
            return "STALE"
        return "VALID"

    def get(self, request, pk):
        area = (
            Area.objects.select_related("city")
            .filter(pk=pk, city__status="ACTIVE")
            .first()
        )
        if area is None:
            return _error(
                "AREA_NOT_FOUND",
                "The requested area does not exist.",
                status.HTTP_404_NOT_FOUND,
            )

        areas_in_city = list(
            _area_queryset().filter(city_id=area.city_id).order_by("area_name")
        )
        report_area = next(
            city_area for city_area in areas_in_city if city_area.pk == area.pk
        )
        readiness_by_area = {
            city_area.pk: compute_area_readiness(city_area)
            for city_area in areas_in_city
        }
        readiness = readiness_by_area[area.pk]
        today = timezone.localdate()
        max_age_days = readiness["max_observation_age_days"]
        observation_rows = []
        for observation in report_area._readiness_rows:
            if observation.indicator_code not in REQUIRED_INDICATORS:
                continue
            observation_rows.append(
                {
                    "indicator_code": observation.indicator_code,
                    "period_start": observation.period_start.isoformat(),
                    "period_end": observation.period_end.isoformat(),
                    "quality_status": observation.quality_status,
                    "availability_status": self._observation_status(
                        observation,
                        today,
                        max_age_days,
                    ),
                    "raw_unit": observation.raw_unit or "Not recorded",
                    "dataset_name": observation.dataset.dataset_name,
                    "data_class": observation.dataset.data_class,
                    "dataset_active": observation.dataset.is_active,
                    "source_name": observation.dataset.source.source_name,
                    "source_owner": observation.dataset.source.owner_name,
                    "source_approval_status": observation.dataset.source.approval_status,
                    "dataset_retrieved_at": observation.dataset.retrieved_at.isoformat(),
                    "spatial_resolution": observation.dataset.spatial_resolution,
                }
            )

        invalid_indicators = sorted(
            {
                row["indicator_code"]
                for row in observation_rows
                if row["availability_status"] in {"INVALID", "FUTURE"}
            }
        )
        stale_indicators = sorted(
            {
                row["indicator_code"]
                for row in observation_rows
                if row["availability_status"] == "STALE"
            }
        )
        data_classes = sorted({row["data_class"] for row in observation_rows})
        coordinates_text = (
            f"{area.latitude}, {area.longitude}"
            if area.latitude is not None and area.longitude is not None
            else "Unavailable"
        )
        latest_period = readiness.get("latest_observation_period") or {}
        latest_period_text = (
            f"{latest_period['start']} to {latest_period['end']}"
            if latest_period.get("start") and latest_period.get("end")
            else "None"
        )
        context = {
            "area": area,
            "coordinates_text": coordinates_text,
            "latest_period_text": latest_period_text,
            "readiness": readiness,
            "required_indicators": list(REQUIRED_INDICATORS),
            "observations": observation_rows,
            "invalid_indicators": invalid_indicators,
            "stale_indicators": stale_indicators,
            "data_classes": data_classes or ["unavailable"],
            "ready_area_count": sum(
                item["assessment_ready"] for item in readiness_by_area.values()
            ),
            "total_area_count": len(areas_in_city),
            "generated_at": timezone.now().isoformat().replace("+00:00", "Z"),
        }

        export_format = request.query_params.get("format", "csv").lower()
        if export_format not in ("csv", "html"):
            return _error(
                "INVALID_EXPORT_FORMAT",
                "Supported export formats are 'csv' and 'html'.",
                status.HTTP_400_BAD_REQUEST,
            )

        if export_format == "html":
            html = render_to_string(
                "cities/area_summary_export.html",
                context,
            )
            response = HttpResponse(
                html,
                content_type="text/html; charset=utf-8",
            )
            response["Content-Disposition"] = (
                f'attachment; filename="heatshield-area-{area.pk}-summary.html"'
            )
            return response

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = (
            f'attachment; filename="heatshield-area-{area.pk}-summary.csv"'
        )
        writer = csv.writer(response)

        def write_row(row):
            writer.writerow([self._csv_safe_cell(value) for value in row])

        write_row(["# HeatShield AI — Area Summary"])
        write_row(["Area ID", area.pk])
        write_row(["Area", area.area_name])
        write_row(["Area Type", area.area_type or "Unspecified"])
        write_row(
            [
                "City",
                f"{area.city.name}, {area.city.state_name} ({area.city.country_code})",
            ]
        )
        write_row(["Coordinates", coordinates_text])
        write_row(["Assessment Readiness", readiness["readiness_status"]])
        write_row(
            [
                "City Area Readiness Context",
                f'{context["ready_area_count"]} ready / {context["total_area_count"]} configured areas',
            ]
        )
        write_row(["Observation Freshness", readiness["freshness_status"]])
        write_row(["Latest Observation Period", latest_period_text])
        write_row(["Observation Age (days)", readiness["observation_age_days"]])
        write_row(["Maximum Observation Age (days)", max_age_days])
        write_row(["Available Required Indicators", ", ".join(readiness["available_indicators"]) or "None"])
        write_row(["Missing Required Indicators", ", ".join(readiness["missing_indicators"]) or "None"])
        write_row(["Invalid Required Indicators", ", ".join(invalid_indicators) or "None"])
        write_row(["Stale Required Indicators", ", ".join(stale_indicators) or "None"])
        write_row(["Data Classification", ", ".join(context["data_classes"])])
        write_row(["Generated At (UTC)", context["generated_at"]])
        writer.writerow([])

        write_row(["# Required Indicator Availability"])
        write_row(["Indicator Code", "Available for Readiness"])
        available = set(readiness["available_indicators"])
        for indicator_code in REQUIRED_INDICATORS:
            write_row(
                [
                    indicator_code,
                    "Available" if indicator_code in available else "Missing or unusable",
                ]
            )
        writer.writerow([])

        write_row(["# Observation Provenance"])
        write_row(
            [
                "Indicator Code",
                "Period Start",
                "Period End",
                "Availability Status",
                "Quality Status",
                "Unit",
                "Dataset",
                "Data Class",
                "Dataset Active",
                "Source",
                "Source Owner",
                "Source Approval",
                "Dataset Retrieved At",
                "Spatial Resolution",
            ]
        )
        for row in observation_rows:
            write_row(
                [
                    row["indicator_code"],
                    row["period_start"],
                    row["period_end"],
                    row["availability_status"],
                    row["quality_status"],
                    row["raw_unit"],
                    row["dataset_name"],
                    row["data_class"],
                    "Yes" if row["dataset_active"] else "No",
                    row["source_name"],
                    row["source_owner"],
                    row["source_approval_status"],
                    row["dataset_retrieved_at"],
                    row["spatial_resolution"],
                ]
            )
        writer.writerow([])
        write_row(["# Readiness Reasons"])
        for reason in readiness["readiness_reasons"] or ["No readiness blockers reported."]:
            write_row([reason])
        writer.writerow([])
        write_row(
            [
                "# Limitations",
                "Assessment readiness is not a heat-risk score. This area summary does not "
                "create or infer a score or risk category; an assessment run must be "
                "requested separately.",
            ]
        )
        write_row(
            [
                "Data caveat",
                "Illustrative datasets are explicitly labelled and are excluded from "
                "assessment readiness; they are not observed weather.",
            ]
        )
        write_row(
            [
                "Readiness caveat",
                "Readiness requires fresh, valid, approved, active observed/derived "
                "observations with aligned periods and configured provisional bounds.",
            ]
        )
        return response


class AreaComparisonView(APIView):
    authentication_classes = (BasicAuthentication, SessionAuthentication)
    permission_classes = [AllowAny]

    def get(self, request):
        raw_ids = request.query_params.getlist("area_id")
        if not raw_ids:
            param = request.query_params.get("area_ids", "")
            raw_ids = [p.strip() for p in param.split(",") if p.strip()]

        area_ids = []
        for val in raw_ids:
            if not val.isdecimal() or int(val) < 1:
                return _error(
                    "INVALID_COMPARISON_REQUEST",
                    f"Invalid area ID: {val!r}. All area IDs must be positive integers.",
                    status.HTTP_400_BAD_REQUEST,
                )
            area_ids.append(int(val))

        unique_ids = list(dict.fromkeys(area_ids))
        if len(unique_ids) < 2:
            return _error(
                "INVALID_COMPARISON_REQUEST",
                "At least two distinct valid area IDs are required for comparison.",
                status.HTTP_400_BAD_REQUEST,
            )

        areas = list(
            _area_queryset()
            .filter(pk__in=unique_ids, city__status="ACTIVE")
        )
        found_ids = {a.pk for a in areas}
        missing = [aid for aid in unique_ids if aid not in found_ids]
        if missing:
            return _error(
                "AREA_NOT_FOUND",
                f"Area(s) not found: {missing}.",
                status.HTTP_404_NOT_FOUND,
            )

        areas_by_id = {a.pk: a for a in areas}
        ordered_areas = [areas_by_id[aid] for aid in unique_ids]

        from apps.assessments.models import AssessmentRun
        from apps.assessments.serializers import (
            AssessmentRunSerializer,
            ordered_recommendation_queryset,
        )

        user = request.user if request.user and request.user.is_authenticated else None

        comparison_results = []
        for area in ordered_areas:
            serialized_area = AreaSerializer(area).data
            assessment_qs = (
                AssessmentRun.objects.filter(area=area)
                .select_related("area", "area__city")
                .prefetch_related(
                    "assessment_indicators",
                    Prefetch(
                        "assessment_recommendations",
                        queryset=ordered_recommendation_queryset(),
                        to_attr="_ordered_assessment_recommendations",
                    ),
                )
            )
            if user and not (user.is_staff or user.is_superuser):
                assessment_qs = assessment_qs.filter(user=user)
            elif not user:
                assessment_qs = assessment_qs.none()

            latest_run = assessment_qs.order_by("-run_at", "-pk").first()
            assessment_data = (
                AssessmentRunSerializer(latest_run).data
                if latest_run is not None
                else None
            )

            comparison_results.append({
                "area": serialized_area,
                "latest_assessment": assessment_data,
            })

        from decimal import Decimal
        scored = [
            item for item in comparison_results
            if item["latest_assessment"] and item["latest_assessment"]["score"] is not None
        ]
        scored_sorted = sorted(
            scored,
            key=lambda x: Decimal(str(x["latest_assessment"]["score"])),
            reverse=True,
        )
        ranking = [
            {
                "rank": idx + 1,
                "area_id": item["area"]["id"],
                "area_name": item["area"]["area_name"],
                "score": item["latest_assessment"]["score"],
                "risk_category": item["latest_assessment"]["risk_category"],
            }
            for idx, item in enumerate(scored_sorted)
        ]

        return Response({
            "comparison_count": len(ordered_areas),
            "results": comparison_results,
            "vulnerability_ranking": ranking,
            "caveats": (
                "Comparative rankings use deterministic relative index scores. "
                "Assessments are scoped to the user's authenticated runs. "
                "Physical measurements are not directly comparable without normalization; "
                "no values are imputed for missing data."
            ),
        })
