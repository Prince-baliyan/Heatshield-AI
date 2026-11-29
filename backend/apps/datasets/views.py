from datetime import date, timedelta
import os
import logging
import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, models
from django.db.models import Count, Q, Prefetch
from django.db.utils import OperationalError, ProgrammingError
from django.utils import timezone
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.generics import ListAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, BasePermission, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.viewsets import ModelViewSet

from apps.cities.models import Area
from apps.cities.readiness import (
    REQUIRED_INDICATORS,
    compute_area_readiness,
)
from apps.cities.serializers import AreaSerializer
from apps.indicators.models import (
    DistrictDemographicProfile,
    DistrictWeatherForecast,
    IndicatorObservation,
    WeatherForecast,
)
from .models import DataIngestionRun, DataSource, Dataset
from .providers.factory import demo_mode_is_allowed, get_weather_provider
from .providers.open_meteo import (
    ARCHIVE_ENDPOINT,
    FORECAST_ENDPOINT,
    HISTORICAL_FORECAST_ENDPOINT,
    OpenMeteoError,
    OpenMeteoProvider,
)
from .services.locations_monitoring import (
    build_locations_monitoring_payload,
    refresh_locations_weather_safely,
)
from .services.open_meteo_district import (
    DistrictForecastImportError,
    MIN_VALID_SAMPLES,
    SPATIAL_METHOD,
)
from .services.open_meteo_forecast import (
    OpenMeteoForecastImportError,
    ensure_area_forecast_fresh,
    import_open_meteo_forecast,
)
from .services.rainviewer import get_rainviewer_radar_payload
from .services.worldpop_import import (
    WORLDPOP_DATASET_NAME,
    WORLDPOP_SOURCE_NAME,
    WORLDPOP_SPATIAL_RESOLUTION,
    WorldPopImportError,
    import_worldpop_district_demographics,
)

LOGGER = logging.getLogger(__name__)
from .serializers import (
    DataSourceAdminSerializer,
    DataSourceListSerializer,
    DatasetAdminSerializer,
    DatasetListSerializer,
    IndicatorObservationAdminSerializer,
    IndicatorObservationListSerializer,
)


def _parse_positive_int_param(name, raw_value):
    if not isinstance(raw_value, str) or not raw_value.isdecimal() or int(raw_value) < 1:
        raise DRFValidationError(
            {
                "error": {
                    "code": "INVALID_QUERY_PARAMETER",
                    "message": f"{name} must be a positive integer.",
                    "details": {name: [f"{name} must be a positive integer."]},
                }
            }
        )
    return int(raw_value)


def _parse_iso_date_param(name, raw_value):
    try:
        return date.fromisoformat(raw_value)
    except (TypeError, ValueError) as error:
        raise DRFValidationError(
            {
                "error": {
                    "code": "INVALID_QUERY_PARAMETER",
                    "message": f"{name} must be an ISO 8601 date (YYYY-MM-DD).",
                    "details": {
                        name: [f"{name} must be an ISO 8601 date (YYYY-MM-DD)."]
                    },
                }
            }
        ) from error


class InventoryPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class IsHeatShieldAdmin(BasePermission):
    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.is_staff or request.user.is_superuser)
        )


class ReadOnlyInventoryListView(ListAPIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = (IsAuthenticated,)
    pagination_class = InventoryPagination

    def get_authenticate_header(self, request):
        return "Session"


class DataSourceListView(ReadOnlyInventoryListView):
    serializer_class = DataSourceListSerializer

    def get_queryset(self):
        queryset = DataSource.objects.annotate(
            dataset_count=Count(
                "datasets",
                filter=Q(
                    datasets__is_active=True,
                    datasets__source__approval_status__iexact="APPROVED",
                ),
                distinct=True,
            )
        )
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            queryset = queryset.filter(approval_status__iexact="APPROVED")
        status_filter = self.request.query_params.get("approval_status")
        search = self.request.query_params.get("search", "").strip()
        if status_filter:
            queryset = queryset.filter(approval_status__iexact=status_filter)
        if search:
            queryset = queryset.filter(
                models.Q(source_name__icontains=search)
                | models.Q(owner_name__icontains=search)
            )
        return queryset.order_by("source_name", "pk")


class DatasetListView(ReadOnlyInventoryListView):
    serializer_class = DatasetListSerializer

    def get_queryset(self):
        queryset = Dataset.objects.select_related("source")
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            queryset = queryset.filter(
                is_active=True,
                source__approval_status__iexact="APPROVED",
            )
        search = self.request.query_params.get("search", "").strip()
        source_id = self.request.query_params.get("source_id")
        data_class = self.request.query_params.get("data_class")
        is_active = self.request.query_params.get("is_active")
        if search:
            queryset = queryset.filter(
                models.Q(dataset_name__icontains=search)
                | models.Q(source__source_name__icontains=search)
            )
        if source_id:
            queryset = queryset.filter(
                source_id=_parse_positive_int_param("source_id", source_id)
            )
        if data_class:
            queryset = queryset.filter(data_class=data_class)
        if is_active in {"true", "false"} and (
            self.request.user.is_staff or self.request.user.is_superuser
        ):
            queryset = queryset.filter(is_active=is_active == "true")
        return queryset.order_by("-retrieved_at", "dataset_name", "pk")


class IndicatorObservationListView(ReadOnlyInventoryListView):
    serializer_class = IndicatorObservationListSerializer

    def get_queryset(self):
        queryset = IndicatorObservation.objects.select_related(
            "area__city", "dataset", "dataset__source"
        )
        if not (self.request.user.is_staff or self.request.user.is_superuser):
            queryset = queryset.filter(
                dataset__is_active=True,
                dataset__source__approval_status__iexact="APPROVED",
            )
        search = self.request.query_params.get("search", "").strip()
        area_id = self.request.query_params.get("area_id")
        dataset_id = self.request.query_params.get("dataset_id")
        indicator_code = self.request.query_params.get("indicator_code")
        quality_status = self.request.query_params.get("quality_status")
        period_start = self.request.query_params.get("period_start")
        period_end = self.request.query_params.get("period_end")
        if search:
            queryset = queryset.filter(
                models.Q(indicator_code__icontains=search)
                | models.Q(area__area_name__icontains=search)
                | models.Q(area__city__name__icontains=search)
                | models.Q(dataset__dataset_name__icontains=search)
            )
        if area_id:
            queryset = queryset.filter(
                area_id=_parse_positive_int_param("area_id", area_id)
            )
        if dataset_id:
            queryset = queryset.filter(
                dataset_id=_parse_positive_int_param("dataset_id", dataset_id)
            )
        if indicator_code:
            queryset = queryset.filter(indicator_code=indicator_code)
        if quality_status:
            queryset = queryset.filter(quality_status=quality_status)
        if period_start:
            queryset = queryset.filter(
                period_start__gte=_parse_iso_date_param("period_start", period_start)
            )
        if period_end:
            queryset = queryset.filter(
                period_end__lte=_parse_iso_date_param("period_end", period_end)
            )
        return queryset.order_by("-period_end", "indicator_code", "pk")


class AdminDataViewSet(ModelViewSet):
    authentication_classes = (SessionAuthentication,)
    permission_classes = (IsHeatShieldAdmin,)
    pagination_class = InventoryPagination
    http_method_names = ("get", "post", "put", "patch", "head", "options")
    search_fields = ()

    def get_authenticate_header(self, request):
        return "Session"

    def apply_search(self, queryset, fields):
        search = self.request.query_params.get("search", "").strip()
        if not search:
            return queryset
        query = models.Q()
        for field in fields:
            query |= models.Q(**{f"{field}__icontains": search})
        return queryset.filter(query)


class DataSourceAdminViewSet(AdminDataViewSet):
    serializer_class = DataSourceAdminSerializer

    def get_queryset(self):
        return self.apply_search(
            DataSource.objects.all(),
            ("source_name", "owner_name", "approval_status"),
        ).order_by("source_name", "pk")


class DatasetAdminViewSet(AdminDataViewSet):
    serializer_class = DatasetAdminSerializer

    def get_queryset(self):
        queryset = Dataset.objects.select_related("source")
        queryset = self.apply_search(
            queryset,
            ("dataset_name", "source__source_name"),
        )
        source_id = self.request.query_params.get("source_id")
        data_class = self.request.query_params.get("data_class")
        is_active = self.request.query_params.get("is_active")
        if source_id:
            queryset = queryset.filter(
                source_id=_parse_positive_int_param("source_id", source_id)
            )
        if data_class:
            queryset = queryset.filter(data_class=data_class)
        if is_active in {"true", "false"}:
            queryset = queryset.filter(is_active=is_active == "true")
        return queryset.order_by("-retrieved_at", "dataset_name", "pk")


class IndicatorObservationAdminViewSet(AdminDataViewSet):
    serializer_class = IndicatorObservationAdminSerializer

    def get_queryset(self):
        queryset = IndicatorObservation.objects.select_related(
            "area__city", "dataset", "dataset__source"
        )
        queryset = self.apply_search(
            queryset,
            (
                "indicator_code",
                "area__area_name",
                "area__city__name",
                "dataset__dataset_name",
            ),
        )
        for parameter in ("area_id", "dataset_id"):
            value = self.request.query_params.get(parameter)
            if value:
                queryset = queryset.filter(
                    **{parameter: _parse_positive_int_param(parameter, value)}
                )
        for parameter in ("indicator_code", "quality_status"):
            value = self.request.query_params.get(parameter)
            if value:
                queryset = queryset.filter(**{parameter: value})
        period_start = self.request.query_params.get("period_start")
        period_end = self.request.query_params.get("period_end")
        if period_start:
            queryset = queryset.filter(
                period_start__gte=_parse_iso_date_param("period_start", period_start)
            )
        if period_end:
            queryset = queryset.filter(
                period_end__lte=_parse_iso_date_param("period_end", period_end)
            )
        return queryset.order_by("-period_end", "indicator_code", "pk")


class AdminAreaListView(ListAPIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = (IsHeatShieldAdmin,)
    pagination_class = InventoryPagination
    serializer_class = AreaSerializer

    def get_authenticate_header(self, request):
        return "Session"

    def get_queryset(self):
        return Area.objects.select_related("city").order_by("city__name", "area_name")


class ForecastRiskView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    def _error(code, message, status=404):
        return Response(
            {"error": {"code": code, "message": message}},
            status=status,
        )

    @staticmethod
    def _risk_for_rows(rows, now, horizon_hours):
        cutoff = now + timedelta(hours=horizon_hours)
        all_window = [row for row in rows if now <= row.valid_at <= cutoff]
        window = [row for row in all_window if row.quality_status == "VALID"]
        temperatures = [
            float(row.value) for row in window
            if row.indicator_code == "AIR_TEMPERATURE" and row.value is not None
        ]
        humidity = [
            float(row.value) for row in window
            if row.indicator_code == "RELATIVE_HUMIDITY" and row.value is not None
        ]
        if not temperatures or not humidity:
            completeness = 0
            quality_status = (
                "MISSING"
                if any(row.quality_status == "MISSING" for row in all_window)
                else "UNAVAILABLE"
            )
            missing_codes = [
                code for code, values in (
                    ("AIR_TEMPERATURE", temperatures),
                    ("RELATIVE_HUMIDITY", humidity),
                )
                if not values
            ]
            reason = (
                "No persisted forecast records exist for this area."
                if not rows
                else f"No valid future forecast points available in the next {horizon_hours} hours (missing: {', '.join(missing_codes)})."
            )
            return {
                "horizon_hours": horizon_hours,
                "risk_zone": "UNAVAILABLE",
                "risk_label": "Unavailable",
                "temperature": round(max(temperatures), 1) if temperatures else None,
                "relative_humidity": round(max(humidity), 1) if humidity else None,
                "data_completeness_percent": completeness,
                "data_quality_status": quality_status,
                "prediction_confidence": {
                    "level": None,
                    "percent": None,
                    "statement": "Not statistically justified. This is a rule-based provisional estimate.",
                },
                "missing_indicators": missing_codes,
                "risk_factors": [reason],
                "recommendations": [
                    "Monitor the area for a later forecast update.",
                    "Do not treat this as a validated heat-risk score.",
                ],
            }

        temperature = max(temperatures)
        humidity_value = max(humidity)
        factors = [f"Maximum temperature: {temperature:.1f} °C"]
        factors.append(f"Maximum relative humidity: {humidity_value:.1f}%")
        if temperature >= 40 or (temperature >= 38 and humidity_value >= 75):
            zone = "RED"
            label = "Provisional high risk"
            recommendations = [
                "Avoid prolonged outdoor heat exposure.",
                "Use water, shade, and heat-safety check-ins.",
                "Review official warnings before making operational decisions.",
            ]
        elif temperature >= 33 or humidity_value >= 70:
            zone = "YELLOW"
            label = "Provisional elevated risk"
            recommendations = [
                "Reduce heat exposure during the warmest part of the forecast period.",
                "Prepare shade and hydration support.",
            ]
        else:
            zone = "GREEN"
            label = "Provisional lower risk"
            recommendations = [
                "Continue routine heat exposure precautions.",
            ]
        total = len(temperatures) + len(humidity)
        expected_points = horizon_hours * 2
        completeness_percent = min(100, round(total * 100 / expected_points))
        quality_status = (
            "PARTIAL"
            if completeness_percent < 100
            else "VALID"
        )
        return {
            "horizon_hours": horizon_hours,
            "risk_zone": zone,
            "risk_label": label,
            "temperature": round(temperature, 1),
            "relative_humidity": round(humidity_value, 1),
            "data_completeness_percent": completeness_percent,
            "data_quality_status": quality_status,
            "prediction_confidence": {
                "level": None,
                "percent": None,
                "statement": "Not statistically justified. This is a rule-based provisional estimate.",
            },
            "missing_indicators": [],
            "risk_factors": factors,
            "recommendations": recommendations,
        }

    def get(self, request, area_id=None):
        if area_id is None:
            raw_area_id = request.query_params.get("area_id")
            if raw_area_id is not None:
                area_id = _parse_positive_int_param("area_id", raw_area_id)
                area = Area.objects.select_related("city").filter(pk=area_id).first()
            else:
                area = (
                    Area.objects.select_related("city")
                    .filter(city__status="ACTIVE", area_type="city")
                    .order_by("pk")
                    .first()
                )
        else:
            area = Area.objects.select_related("city").filter(pk=area_id).first()
        if area is None:
            return self._error("AREA_NOT_FOUND", "The requested area was not found.")

        try:
            ensure_area_forecast_fresh(area)
        except OpenMeteoForecastImportError:
            LOGGER.exception(
                "Automatic forecast refresh failed for area %s in ForecastRiskView.",
                area.pk,
            )

        now = timezone.now()
        latest_retrieval = (
            WeatherForecast.objects.filter(area=area)
            .order_by("-retrieved_at")
            .values_list("retrieved_at", flat=True)
            .first()
        )
        rows = (
            list(
                WeatherForecast.objects.select_related("source").filter(
                    area=area,
                    retrieved_at=latest_retrieval,
                )
            )
            if latest_retrieval
            else []
        )
        horizons = [
            self._risk_for_rows(rows, now, hours)
            for hours in (24, 48, 72)
        ]
        latest_source = rows[0].source if rows else None
        missing_data = not bool(latest_retrieval) or any(
            h["risk_zone"] == "UNAVAILABLE" for h in horizons
        )
        missing_data_reason = None
        if not latest_retrieval:
            latest_failure = (
                DataIngestionRun.objects.filter(
                    area=area,
                    operation="forecast",
                    status="FAILED",
                )
                .order_by("-started_at", "-pk")
                .first()
            )
            if latest_failure and latest_failure.message:
                missing_data_reason = (
                    f"No persisted forecast records exist for {area.area_name}; "
                    f"latest ingestion failed ({latest_failure.error_code or 'ERROR'}: {latest_failure.message})."
                )
            else:
                missing_data_reason = (
                    f"No persisted forecast records exist for {area.area_name}."
                )
        elif any(h["risk_zone"] == "UNAVAILABLE" for h in horizons):
            unavailable_horizons = [
                f"{h['horizon_hours']}h"
                for h in horizons
                if h["risk_zone"] == "UNAVAILABLE"
            ]
            missing_data_reason = (
                f"Persisted forecast snapshot ({latest_retrieval.isoformat()}) lacks complete "
                f"valid future temperature/humidity values for horizon(s): {', '.join(unavailable_horizons)}."
            )

        district_available = False
        try:
            district_available = DistrictWeatherForecast.objects.filter(
                quality_status="VALID",
                valid_at__gt=now,
                valid_sample_count__gte=MIN_VALID_SAMPLES,
            ).exists()
        except (ProgrammingError, OperationalError):
            district_available = False

        return Response({
            "area": {
                "id": area.pk,
                "name": area.area_name,
                "city": area.city.name,
            },
            "classification": "forecast",
            "method": "Provisional rule-based forecast indicators",
            "not_ai_accuracy": True,
            "not_ml_model": True,
            "source": latest_source.source_name if latest_source else None,
            "source_url": latest_source.official_url if latest_source else None,
            "retrieved_at": latest_retrieval.isoformat() if latest_retrieval else None,
            "horizons": horizons,
            "missing_data": missing_data,
            "missing_data_reason": missing_data_reason,
            "district_boundaries_available": True,
            "district_coverage_note": (
                "District polygons use interior grid spatial sampling from Open-Meteo forecasts where available; districts without sufficient valid samples remain grey."
                if district_available
                else "Verified district polygons are available, but district-linked weather forecasts are not yet persisted; district zones remain grey."
            ),
        })


class DistrictRiskView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    @lru_cache(maxsize=1)
    def _load_boundaries():
        data_path = Path(__file__).resolve().parent / "data" / "india_up_adm2.geojson"
        metadata_path = data_path.with_suffix(".metadata.json")
        with data_path.open("r", encoding="utf-8") as boundary_file:
            geojson = json.load(boundary_file)
        with metadata_path.open("r", encoding="utf-8") as metadata_file:
            metadata = json.load(metadata_file)
        return geojson, metadata

    @staticmethod
    def _heat_index_celsius(temp_c: float, rh_percent: float) -> float:
        """Compute NWS Steadman/Rothfusz apparent temperature in degrees Celsius."""
        temp_f = temp_c * 9.0 / 5.0 + 32.0
        steadman_f = 0.5 * (temp_f + 61.0 + ((temp_f - 68.0) * 1.2) + (rh_percent * 0.094))
        hi_f = steadman_f
        if (steadman_f + temp_f) / 2.0 >= 80.0:
            hi_f = (
                -42.379
                + 2.04901523 * temp_f
                + 10.14333127 * rh_percent
                - 0.22475541 * temp_f * rh_percent
                - 0.00683783 * temp_f * temp_f
                - 0.05481717 * rh_percent * rh_percent
                + 0.00122874 * temp_f * temp_f * rh_percent
                + 0.00085282 * temp_f * rh_percent * rh_percent
                - 0.00000199 * temp_f * temp_f * rh_percent * rh_percent
            )
            if rh_percent < 13.0 and 80.0 <= temp_f <= 112.0:
                hi_f -= ((13.0 - rh_percent) / 4.0) * ((17.0 - abs(temp_f - 95.0)) / 17.0) ** 0.5
            elif rh_percent > 85.0 and 80.0 <= temp_f <= 87.0:
                hi_f += ((rh_percent - 85.0) / 10.0) * ((87.0 - temp_f) / 5.0)
        return (hi_f - 32.0) * 5.0 / 9.0

    @classmethod
    def _zone_for_district_rows(cls, rows, retrieved_at, horizon_hours):
        by_valid_at = {}
        for row in rows:
            if row.value is None:
                continue
            by_valid_at.setdefault(row.valid_at, {})[row.indicator_code] = row

        coincident_hours = []
        for valid_at, indicators in by_valid_at.items():
            temp_row = indicators.get("AIR_TEMPERATURE")
            rh_row = indicators.get("RELATIVE_HUMIDITY")
            if temp_row is None or rh_row is None:
                continue
            t_val = float(temp_row.value)
            rh_val = float(rh_row.value)
            hi_val = cls._heat_index_celsius(t_val, rh_val)
            min_samples = min(temp_row.valid_sample_count, rh_row.valid_sample_count)
            sample_pts = max(temp_row.sample_point_count, rh_row.sample_point_count)
            coincident_hours.append(
                (valid_at, t_val, rh_val, hi_val, min_samples, sample_pts, temp_row)
            )

        if not coincident_hours:
            return None

        # Use the coincident hour with highest thermal stress (Heat Index, tie-breaking by Air Temp)
        peak_valid_at, temperature, humidity_value, peak_hi, min_samples, sample_pts, ref_row = max(
            coincident_hours,
            key=lambda item: (item[3], item[1], item[2]),
        )
        max_hi = max(item[3] for item in coincident_hours)
        if temperature >= 45 or max_hi >= 51 or (temperature >= 42 and humidity_value >= 65):
            zone = "RED"
            category = "Extreme"
            label = "Extreme risk"
        elif temperature >= 40 or max_hi >= 41 or (temperature >= 38 and humidity_value >= 75):
            zone = "ORANGE"
            category = "High"
            label = "High risk"
        elif temperature >= 33 or max_hi >= 32 or (temperature >= 29 and humidity_value >= 70):
            zone = "YELLOW"
            category = "Moderate"
            label = "Moderate risk"
        else:
            zone = "GREEN"
            category = "Low"
            label = "Low risk"

        # Provisional HeatShield weighted index score is only supported inside [25, 45] °C and [30, 90]% RH
        risk_score = None
        if 25.0 <= temperature <= 45.0 and 30.0 <= humidity_value <= 90.0:
            t_norm = (temperature - 25.0) / 20.0
            rh_norm = (humidity_value - 30.0) / 60.0
            risk_score = round((0.70 * t_norm + 0.30 * rh_norm) * 100.0, 2)

        data_quality = (
            "VALID"
            if sample_pts > 0 and min_samples >= sample_pts
            else "PARTIAL"
        )
        return {
            "risk_zone": zone,
            "risk_category": category,
            "risk_label": label,
            "temperature": round(temperature, 1),
            "relative_humidity": round(humidity_value, 1),
            "heat_index_c": round(peak_hi, 1),
            "risk_score": risk_score,
            "forecast_timestamp": peak_valid_at.isoformat(),
            "horizon_hours": horizon_hours,
            "source": ref_row.source.source_name,
            "source_url": ref_row.source.official_url,
            "retrieved_at": retrieved_at.isoformat(),
            "spatial_method": ref_row.spatial_method,
            "sample_point_count": sample_pts,
            "valid_sample_count": min_samples,
            "data_quality": data_quality,
        }

    def get(self, request):
        raw_horizon = request.query_params.get("horizon", "24")
        if raw_horizon not in {"24", "48", "72"}:
            raise DRFValidationError(
                {
                    "error": {
                        "code": "INVALID_QUERY_PARAMETER",
                        "message": "horizon must be 24, 48, or 72.",
                        "details": {"horizon": ["horizon must be 24, 48, or 72."]},
                    }
                }
            )
        horizon_hours = int(raw_horizon)

        try:
            geojson, metadata = self._load_boundaries()
        except (FileNotFoundError, json.JSONDecodeError):
            return Response({
                "classification": "district-heatmap-unavailable",
                "district_boundaries_available": False,
                "district_boundary_count": 0,
                "horizon_hours": horizon_hours,
                "districts": [],
                "geojson": {"type": "FeatureCollection", "features": []},
                "source": "Verified district boundary file unavailable.",
                "retrieved_at": None,
                "limitations": ["District polygons could not be loaded."],
            })

        now = timezone.now()
        latest_retrieved = None
        rows_by_district = {}
        try:
            latest_retrieved = (
                DistrictWeatherForecast.objects.order_by("-retrieved_at")
                .values_list("retrieved_at", flat=True)
                .first()
            )
            if latest_retrieved is not None:
                valid_rows = (
                    DistrictWeatherForecast.objects.select_related("source")
                    .filter(
                        retrieved_at=latest_retrieved,
                        valid_at__gte=now,
                        valid_at__lte=now + timedelta(hours=horizon_hours),
                        quality_status="VALID",
                        valid_sample_count__gte=MIN_VALID_SAMPLES,
                    )
                )
                for row in valid_rows:
                    rows_by_district.setdefault(row.district_id, []).append(row)
        except (ProgrammingError, OperationalError):
            latest_retrieved = None
            rows_by_district = {}

        districts = []
        available_count = 0
        demographics_by_id = {}
        demo_available_count = 0
        demo_failed_count = 0
        demo_latest_retrieved = None
        try:
            for profile in DistrictDemographicProfile.objects.select_related("source").filter(data_year=2025):
                demographics_by_id[profile.district_id] = profile
                if profile.status == "AVAILABLE":
                    demo_available_count += 1
                elif profile.status == "FAILED":
                    demo_failed_count += 1
                if demo_latest_retrieved is None or profile.retrieved_at > demo_latest_retrieved:
                    demo_latest_retrieved = profile.retrieved_at
        except (ProgrammingError, OperationalError):
            demographics_by_id = {}

        for feature in geojson["features"]:
            properties = feature["properties"]
            district_id = properties["shapeID"]
            district_name = properties["shapeName"]
            district_rows = rows_by_district.get(district_id, [])
            risk = (
                self._zone_for_district_rows(district_rows, latest_retrieved, horizon_hours)
                if district_rows and latest_retrieved is not None
                else None
            )
            if risk:
                available_count += 1
            demo_profile = demographics_by_id.get(district_id)
            districts.append({
                "district_id": district_id,
                "district_iso": properties["shapeISO"],
                "district_name": district_name,
                "risk_zone": risk["risk_zone"] if risk else "GREY",
                "risk_category": risk["risk_category"] if risk else "No valid data",
                "risk_label": risk["risk_label"] if risk else "No valid data",
                "temperature": risk["temperature"] if risk else None,
                "relative_humidity": risk["relative_humidity"] if risk else None,
                "heat_index_c": risk["heat_index_c"] if risk else None,
                "risk_score": risk["risk_score"] if risk else None,
                "forecast_timestamp": risk["forecast_timestamp"] if risk else None,
                "horizon_hours": horizon_hours,
                "source": risk["source"] if risk else None,
                "source_url": risk["source_url"] if risk else None,
                "retrieved_at": risk["retrieved_at"] if risk else None,
                "spatial_method": risk["spatial_method"] if risk else SPATIAL_METHOD,
                "sample_point_count": risk["sample_point_count"] if risk else 0,
                "valid_sample_count": risk["valid_sample_count"] if risk else 0,
                "data_quality": risk["data_quality"] if risk else "UNAVAILABLE",
                "data_status": "AVAILABLE" if risk else "UNAVAILABLE",
                "demographics": _serialize_district_demographics(demo_profile),
            })

        return Response({
            "classification": "district-heatmap",
            "district_boundaries_available": True,
            "district_boundary_count": len(districts),
            "districts_with_data_count": available_count,
            "horizon_hours": horizon_hours,
            "districts": districts,
            "geojson": geojson,
            "zones": {
                "green": "Green — Low heat risk (coincident peak T < 33 °C and Heat Index < 32 °C).",
                "yellow": "Yellow — Moderate heat risk (coincident T >= 33 °C or Heat Index >= 32 °C).",
                "orange": "Orange — High heat risk (coincident T >= 40 °C or Heat Index >= 41 °C).",
                "red": "Red — Extreme heat risk (coincident T >= 45 °C or Heat Index >= 51 °C).",
                "grey": "Grey — No valid data (< 3 of 5 interior spatial grid samples).",
            },
            "source": metadata["source_name"],
            "boundary_metadata": metadata,
            "spatial_aggregation": {
                "method": SPATIAL_METHOD,
                "min_valid_samples": MIN_VALID_SAMPLES,
                "horizon_hours": horizon_hours,
                "coincident_pairing": True,
            },
            "demographic_summary": {
                "source": WORLDPOP_SOURCE_NAME,
                "dataset": WORLDPOP_DATASET_NAME,
                "data_year": 2025,
                "spatial_resolution": WORLDPOP_SPATIAL_RESOLUTION,
                "is_modelled_estimate": True,
                "available_count": demo_available_count,
                "failed_count": demo_failed_count,
                "pending_count": max(0, len(districts) - demo_available_count - demo_failed_count),
                "retrieved_at": demo_latest_retrieved.isoformat() if demo_latest_retrieved else None,
            },
            "retrieved_at": latest_retrieved.isoformat() if latest_retrieved and available_count else None,
            "limitations": [
                "District polygons are sourced from geoBoundaries gbOpen; administrative vintage and district names require official operational confirmation.",
                "District risk values are computed from coincident hourly temperature and humidity pairs averaged across >= 3 of 5 interior forecast grid sample points, never from non-coincident nocturnal humidity peaks or single-city observations.",
                "No district polygons or district measurements were fabricated.",
            ],
        })


def _serialize_district_demographics(profile):
    if profile is None:
        return {
            "status": "UNAVAILABLE",
            "source": WORLDPOP_SOURCE_NAME,
            "dataset": WORLDPOP_DATASET_NAME,
            "data_year": 2025,
            "spatial_resolution": WORLDPOP_SPATIAL_RESOLUTION,
            "is_modelled_estimate": True,
            "retrieved_at": None,
            "total_population": None,
            "area_km2": None,
            "population_density": None,
            "children_population": None,
            "working_age_population": None,
            "elderly_population": None,
            "children_percentage": None,
            "working_age_percentage": None,
            "elderly_percentage": None,
            "vulnerable_percentage": None,
            "agesex_coverage": None,
            "age_sum_difference": None,
            "bands": {},
            "error_message": None,
        }
    return {
        "status": profile.status,
        "source": profile.source.source_name,
        "dataset": profile.dataset_name,
        "data_year": profile.data_year,
        "spatial_resolution": profile.spatial_resolution,
        "is_modelled_estimate": True,
        "retrieved_at": profile.retrieved_at.isoformat() if profile.retrieved_at else None,
        "total_population": float(profile.total_population) if profile.total_population is not None else None,
        "area_km2": float(profile.area_km2) if profile.area_km2 is not None else None,
        "population_density": float(profile.population_density) if profile.population_density is not None else None,
        "children_population": float(profile.children_population) if profile.children_population is not None else None,
        "working_age_population": float(profile.working_age_population) if profile.working_age_population is not None else None,
        "elderly_population": float(profile.elderly_population) if profile.elderly_population is not None else None,
        "children_percentage": float(profile.children_percentage) if profile.children_percentage is not None else None,
        "working_age_percentage": float(profile.working_age_percentage) if profile.working_age_percentage is not None else None,
        "elderly_percentage": float(profile.elderly_percentage) if profile.elderly_percentage is not None else None,
        "vulnerable_percentage": float(profile.vulnerable_percentage) if profile.vulnerable_percentage is not None else None,
        "agesex_coverage": float(profile.agesex_coverage) if profile.agesex_coverage is not None else None,
        "age_sum_difference": float(profile.age_sum_difference) if profile.age_sum_difference is not None else None,
        "bands": profile.band_breakdown or {},
        "error_message": profile.error_message or None,
    }


class DistrictDemographicsView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        year = 2025
        raw_year = request.query_params.get("year")
        if raw_year is not None:
            year = _parse_positive_int_param("year", raw_year)
        try:
            profiles = list(
                DistrictDemographicProfile.objects.select_related("source")
                .filter(data_year=year)
                .order_by("district_name")
            )
        except (ProgrammingError, OperationalError):
            profiles = []
        items = [
            {
                "district_id": p.district_id,
                "district_name": p.district_name,
                **_serialize_district_demographics(p),
            }
            for p in profiles
        ]
        return Response({
            "source": WORLDPOP_SOURCE_NAME,
            "dataset": WORLDPOP_DATASET_NAME,
            "data_year": year,
            "spatial_resolution": WORLDPOP_SPATIAL_RESOLUTION,
            "is_modelled_estimate": True,
            "count": len(items),
            "available_count": sum(1 for item in items if item["status"] == "AVAILABLE"),
            "failed_count": sum(1 for item in items if item["status"] == "FAILED"),
            "districts": items,
        })


class DistrictDemographicsRefreshView(APIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = (IsHeatShieldAdmin,)

    def get_authenticate_header(self, request):
        return "Session"

    def post(self, request):
        force = bool(request.data.get("force", False))
        year = int(request.data.get("year", 2025))
        try:
            summary = import_worldpop_district_demographics(year=year, force=force)
        except WorldPopImportError as error:
            return Response(
                {"error": {"code": error.code, "message": str(error)}},
                status=400,
            )
        return Response(summary)


class WeatherDataView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @staticmethod
    def _error(code, message, http_status=400):
        return Response(
            {"error": {"code": code, "message": message}},
            status=http_status,
        )

    @staticmethod
    def _build_data_classes_summary(
        area,
        now,
        latest_rows,
        valid_forecasts,
        *,
        include_historical: bool = False,
    ):
        # A. Current Open-Meteo Forecast (persisted forecast model grid values)
        nearest_valid_at = valid_forecasts[0].valid_at if valid_forecasts else None
        nearest_slot = (
            [row for row in valid_forecasts if row.valid_at == nearest_valid_at]
            if nearest_valid_at
            else []
        )
        slot_values = {
            row.indicator_code: {
                "value": float(row.value) if row.value is not None else None,
                "unit": row.unit,
            }
            for row in nearest_slot
        }
        current_forecast = {
            "label": "Current Forecast",
            "classification": "forecast",
            "is_forecast": True,
            "assessment_eligible": False,
            "endpoint": FORECAST_ENDPOINT,
            "source": latest_rows[0].source.source_name if latest_rows else "Open-Meteo Weather API",
            "retrieved_at": latest_rows[0].retrieved_at.isoformat() if latest_rows else None,
            "valid_at": nearest_valid_at.isoformat() if nearest_valid_at else None,
            "values": slot_values,
            "note": "Forecast model output from Open-Meteo /v1/forecast; displayed as forecast context only and excluded from weighted-relative-index-v1 observation scoring.",
        }

        # B. Historical Weather (Archive / Reanalysis persisted observations)
        all_obs = list(
            IndicatorObservation.objects.select_related("dataset", "dataset__source")
            .filter(area=area)
            .order_by("-period_end", "-dataset__retrieved_at", "indicator_code")
        )
        latest_archive_rows = []
        if all_obs:
            latest_period = all_obs[0].period_end
            latest_archive_rows = [
                obs for obs in all_obs if obs.period_end == latest_period
            ]
        archive_values = {
            obs.indicator_code: {
                "value": float(obs.raw_value_numeric) if obs.raw_value_numeric is not None else None,
                "unit": obs.raw_unit,
                "quality_status": obs.quality_status,
            }
            for obs in latest_archive_rows
        }
        historical_hourly_preview = None
        if include_historical and area.latitude is not None and area.longitude is not None:
            try:
                end_day = timezone.localdate() - timedelta(days=1)
                start_day = end_day - timedelta(days=1)
                archive_hourly = OpenMeteoProvider().fetch_historical_hourly(
                    area.latitude,
                    area.longitude,
                    start_day,
                    end_day,
                    timezone="Asia/Kolkata",
                )
                valid_hourly = [
                    rec for rec in archive_hourly["records"]
                    if rec["values"].get("AIR_TEMPERATURE") is not None
                ]
                latest_hour = valid_hourly[-1] if valid_hourly else None
                if latest_hour:
                    historical_hourly_preview = {
                        "valid_at": latest_hour["valid_at"].isoformat(),
                        "values": {
                            code: (float(val) if val is not None else None)
                            for code, val in latest_hour["values"].items()
                        },
                        "units": archive_hourly["units"],
                    }
            except OpenMeteoError:
                historical_hourly_preview = None

        historical_weather = {
            "label": "Historical Weather (Reanalysis)",
            "classification": "historical_reanalysis",
            "is_reanalysis_modelled": True,
            "is_direct_station_observation": False,
            "endpoint": ARCHIVE_ENDPOINT,
            "source": latest_archive_rows[0].dataset.source.source_name if latest_archive_rows else "Open-Meteo Weather API",
            "dataset_name": latest_archive_rows[0].dataset.dataset_name if latest_archive_rows else None,
            "data_class": latest_archive_rows[0].dataset.data_class if latest_archive_rows else None,
            "assessment_eligible": bool(latest_archive_rows and latest_archive_rows[0].dataset.assessment_eligible),
            "retrieved_at": latest_archive_rows[0].retrieved_at.isoformat() if latest_archive_rows and latest_archive_rows[0].retrieved_at else None,
            "period_start": latest_archive_rows[0].period_start.isoformat() if latest_archive_rows and latest_archive_rows[0].period_start else None,
            "period_end": latest_archive_rows[0].period_end.isoformat() if latest_archive_rows and latest_archive_rows[0].period_end else None,
            "values": archive_values,
            "hourly_reanalysis_sample": historical_hourly_preview,
            "note": "Modelled/reanalysis archive data from Open-Meteo /v1/archive; not direct ground station observations.",
        }

        # C. Historical Forecast (Archived forecast runs: valid_at < retrieved_at / now)
        elapsed_forecast_rows = list(
            WeatherForecast.objects.select_related("source")
            .filter(area=area, quality_status="VALID", valid_at__lt=now)
            .order_by("-valid_at", "-retrieved_at")[:8]
        )
        hist_forecast_sample = None
        if elapsed_forecast_rows:
            sample_valid = elapsed_forecast_rows[0].valid_at
            sample_ret = elapsed_forecast_rows[0].retrieved_at
            slot_rows = [
                r for r in elapsed_forecast_rows
                if r.valid_at == sample_valid and r.retrieved_at == sample_ret
            ]
            hist_forecast_sample = {
                "source": elapsed_forecast_rows[0].source.source_name,
                "endpoint": HISTORICAL_FORECAST_ENDPOINT,
                "forecast_initialized_at": sample_ret.isoformat(),
                "valid_at": sample_valid.isoformat(),
                "values": {
                    r.indicator_code: {
                        "value": float(r.value) if r.value is not None else None,
                        "unit": r.unit,
                    }
                    for r in slot_rows
                },
            }
        elif include_historical and area.latitude is not None and area.longitude is not None:
            try:
                end_day = timezone.localdate() - timedelta(days=1)
                start_day = end_day - timedelta(days=1)
                hf = OpenMeteoProvider().fetch_historical_forecast_hourly(
                    area.latitude,
                    area.longitude,
                    start_day,
                    end_day,
                    timezone="Asia/Kolkata",
                )
                valid_hf = [
                    rec for rec in hf["records"]
                    if rec["values"].get("AIR_TEMPERATURE") is not None
                ]
                latest_hf = valid_hf[-1] if valid_hf else None
                if latest_hf:
                    hist_forecast_sample = {
                        "source": "Open-Meteo Historical Forecast API",
                        "endpoint": HISTORICAL_FORECAST_ENDPOINT,
                        "forecast_initialized_at": timezone.now().isoformat(),
                        "valid_at": latest_hf["valid_at"].isoformat(),
                        "values": {
                            code: {
                                "value": float(val) if val is not None else None,
                                "unit": hf["units"].get(code),
                            }
                            for code, val in latest_hf["values"].items()
                        },
                    }
            except OpenMeteoError:
                hist_forecast_sample = None

        historical_forecast = {
            "label": "Historical Forecast (Archived Run)",
            "classification": "historical_forecast",
            "assessment_eligible": False,
            "endpoint": HISTORICAL_FORECAST_ENDPOINT,
            "sample": hist_forecast_sample,
            "note": "Archived forecast run output from Open-Meteo Historical Forecast API; preserves both initialization/retrieval time and valid time.",
        }

        # D. Assessment-Eligible Observations (strict backend readiness & scoring rules)
        readiness = compute_area_readiness(area)
        today = timezone.localdate()
        current_max_age = getattr(settings, "MAX_OBSERVATION_AGE_DAYS", 7)
        hist_max_age = getattr(settings, "HISTORICAL_OBSERVATION_MAX_AGE_DAYS", 365)
        eligible_rows = [
            obs for obs in all_obs
            if obs.dataset.is_active
            and obs.dataset.assessment_eligible
            and obs.dataset.data_class in {"observed", "derived"}
            and (obs.dataset.source.approval_status or "").strip().upper() == "APPROVED"
            and obs.quality_status == "VALID"
            and obs.period_end is not None
            and obs.period_end <= today
        ]
        current_dates = sorted({
            obs.period_end.isoformat()
            for obs in eligible_rows
            if (today - obs.period_end).days <= current_max_age
        }, reverse=True)
        historical_dates = sorted({
            obs.period_end.isoformat()
            for obs in eligible_rows
            if (today - obs.period_end).days <= hist_max_age
        }, reverse=True)
        assessment_eligible_observations = {
            "label": "Assessment-Eligible Observations",
            "classification": "assessment_eligible_observations",
            "readiness_status": readiness["readiness_status"],
            "assessment_ready": readiness["assessment_ready"],
            "readiness_reasons": readiness["readiness_reasons"],
            "current_window_max_age_days": current_max_age,
            "historical_window_max_age_days": hist_max_age,
            "current_window_eligible_dates": current_dates,
            "historical_window_eligible_dates": historical_dates,
            "note": "Only active, approved, assessment_eligible=true datasets with valid aligned temperature and humidity within window limits can be scored by weighted-relative-index-v1.",
        }

        return {
            "current_forecast": current_forecast,
            "historical_weather": historical_weather,
            "historical_forecast": historical_forecast,
            "assessment_eligible_observations": assessment_eligible_observations,
        }

    def get(self, request):
        area_id_param = request.query_params.get("area_id")
        location = request.query_params.get("location", "Meerut").strip()
        scenario_id = request.query_params.get("scenario", "standard")
        include_historical = request.query_params.get("include_historical") in {"1", "true"}

        if not location and not area_id_param:
            return self._error(
                "INVALID_WEATHER_REQUEST",
                "Location is required.",
            )

        provider_name = (
            request.query_params.get("provider")
            or os.getenv("WEATHER_DATA_PROVIDER", "open_meteo")
        ).strip().lower()
        demo_enabled = demo_mode_is_allowed()

        try:
            provider = get_weather_provider(provider_name)
        except ValueError as error:
            return self._error("WEATHER_PROVIDER_UNAVAILABLE", str(error))
        except ImportError:
            return self._error(
                "WEATHER_PROVIDER_UNAVAILABLE",
                "The configured weather provider is unavailable.",
            )

        if provider_name == "demo":
            if not demo_enabled:
                return self._error(
                    "WEATHER_PROVIDER_UNAVAILABLE",
                    "Illustrative demo mode is disabled.",
                    503,
                )
        elif provider_name not in {"imd", "open_meteo"}:
            return self._error(
                "WEATHER_PROVIDER_UNAVAILABLE",
                f"Unsupported weather provider: {provider_name}",
                503,
            )
        elif provider_name == "open_meteo":
            area = None
            if area_id_param is not None:
                parsed_area_id = _parse_positive_int_param("area_id", area_id_param)
                area = (
                    Area.objects.select_related("city")
                    .filter(pk=parsed_area_id, city__status="ACTIVE")
                    .exclude(latitude__isnull=True)
                    .exclude(longitude__isnull=True)
                    .first()
                )
            elif "," in location:
                latitude_text, longitude_text = (
                    value.strip() for value in location.split(",", 1)
                )
                area = (
                    Area.objects.select_related("city")
                    .filter(latitude=latitude_text, longitude=longitude_text)
                    .first()
                )
            else:
                area = (
                    Area.objects.select_related("city")
                    .filter(city__status="ACTIVE")
                    .filter(
                        Q(area_name__iexact=location)
                        | Q(city__name__iexact=location)
                    )
                    .exclude(latitude__isnull=True)
                    .exclude(longitude__isnull=True)
                    .first()
                )
            if area is None:
                return self._error(
                    "WEATHER_PROVIDER_UNAVAILABLE",
                    "A configured active location with coordinates is required.",
                    503,
                )
            location = f"{area.latitude},{area.longitude}"
            scenario_id = None

        try:
            if provider_name == "open_meteo":
                now = timezone.now()
                try:
                    ensure_area_forecast_fresh(area)
                except OpenMeteoForecastImportError:
                    LOGGER.exception(
                        "Automatic forecast refresh failed for area %s.",
                        area.pk,
                    )

                forecasts = (
                    WeatherForecast.objects.select_related("source")
                    .filter(area=area)
                    .order_by("-retrieved_at", "valid_at", "indicator_code")
                )
                if forecasts:
                    latest_retrieved = forecasts.first().retrieved_at
                    latest_snapshot = forecasts.filter(retrieved_at=latest_retrieved)
                else:
                    latest_snapshot = WeatherForecast.objects.none()

                latest_rows = list(latest_snapshot)
                valid_forecasts = [
                    row for row in latest_rows
                    if row.quality_status == "VALID"
                    and row.valid_at >= now
                ]
                missing_count = sum(
                    row.quality_status == "MISSING" for row in latest_rows
                )
                latest_run = (
                    DataIngestionRun.objects.filter(
                        area=area,
                        operation="forecast",
                    )
                    .order_by("-started_at")
                    .first()
                )
                weather_data = {
                    "source": (
                        latest_rows[0].source.source_name
                        if latest_rows
                        else "Open-Meteo"
                    ),
                    "data_class": "derived",
                    "location": area.area_name,
                    "spatial_resolution": (
                        latest_rows[0].spatial_resolution
                        if latest_rows
                        else "Provider-resolved forecast model grid point"
                    ),
                    "retrieved_at": (
                        latest_rows[0].retrieved_at.isoformat()
                        if latest_rows
                        else None
                    ),
                    "observations": [
                        {
                            "indicator_code": row.indicator_code,
                            "value": (
                                str(row.value)
                                if row.value is not None
                                else None
                            ),
                            "unit": row.unit,
                            "measurement_period": "Forecast valid period",
                            "valid_at": row.valid_at.isoformat(),
                            "quality_status": row.quality_status,
                            "source_record_id": row.source_record_id,
                        }
                        for row in valid_forecasts
                    ],
                    "quality_status": (
                        "PARTIAL"
                        if missing_count
                        else "VALID"
                        if valid_forecasts
                        else "NO_PERSISTED_FORECAST"
                    ),
                    "classification": "forecast",
                    "missing_data": {
                        "count": missing_count,
                        "indicators": sorted({
                            row.indicator_code
                            for row in latest_rows
                            if row.quality_status == "MISSING"
                        }),
                    },
                    "ingestion_run": (
                        {
                            "id": latest_run.pk,
                            "status": latest_run.status,
                            "completed_at": (
                                latest_run.completed_at.isoformat()
                                if latest_run.completed_at
                                else None
                            ),
                        }
                        if latest_run
                        else None
                    ),
                    "forecast_horizon_hours": [
                        hours for hours in (24, 48, 72)
                        if any(
                            row.valid_at <= now + timedelta(hours=hours)
                            for row in valid_forecasts
                        )
                    ],
                    "data_classes": self._build_data_classes_summary(
                        area,
                        now,
                        latest_rows,
                        valid_forecasts,
                        include_historical=include_historical,
                    ),
                }
            else:
                weather_data = provider.fetch_weather(
                    location,
                    scenario_id=scenario_id,
                )
            return Response(weather_data)
        except (ValueError, ImportError) as error:
            if isinstance(error, ImportError):
                return self._error(
                    "WEATHER_PROVIDER_UNAVAILABLE",
                    "The configured weather provider is unavailable.",
                )
            return self._error("INVALID_WEATHER_REQUEST", str(error))


class DataReadinessView(APIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = (IsAuthenticated,)

    def get_authenticate_header(self, request):
        return "Session"

    def get(self, request):
        is_admin = request.user.is_staff or request.user.is_superuser
        sources = DataSource.objects.all()
        runs = DataIngestionRun.objects.select_related("source", "area", "dataset")
        observations = IndicatorObservation.objects.select_related(
            "dataset",
            "dataset__source",
        )
        forecasts = WeatherForecast.objects.select_related("source", "area")
        if not is_admin:
            sources = sources.filter(approval_status__iexact="APPROVED")
            runs = runs.filter(source__approval_status__iexact="APPROVED")
            observations = observations.filter(
                dataset__is_active=True,
                dataset__source__approval_status__iexact="APPROVED",
            )
            forecasts = forecasts.filter(source__approval_status__iexact="APPROVED")

        areas = list(
            Area.objects.filter(city__status="ACTIVE")
            .select_related("city")
            .prefetch_related(
                Prefetch(
                    "indicator_observations",
                    queryset=observations.order_by(
                        "-period_end",
                        "indicator_code",
                        "pk",
                    ),
                    to_attr="_readiness_rows",
                )
            )
            .order_by("city__name", "area_name")
        )
        area_summaries = []
        for area in areas:
            readiness = compute_area_readiness(area)
            area_summaries.append(
                {
                    "area_id": area.pk,
                    "area_name": area.area_name,
                    "city_name": area.city.name,
                    "area_type": area.area_type,
                    "assessment_ready": readiness["assessment_ready"],
                    "available_indicators": readiness["available_indicators"],
                    "missing_indicators": readiness["missing_indicators"],
                    "freshness_status": readiness["freshness_status"],
                    "observation_age_days": readiness["observation_age_days"],
                    "readiness_reasons": readiness["readiness_reasons"],
                }
            )

        available_indicators = sorted(
            set(
                observations.filter(
                    quality_status="VALID",
                    raw_value_numeric__isnull=False,
                    dataset__data_class__in=("observed", "derived"),
                    dataset__is_active=True,
                ).values_list("indicator_code", flat=True)
            )
        )
        assessment_eligible_indicators = sorted(
            set(
                observations.filter(
                    quality_status="VALID",
                    raw_value_numeric__isnull=False,
                    dataset__data_class__in=("observed", "derived"),
                    dataset__is_active=True,
                    dataset__assessment_eligible=True,
                ).values_list("indicator_code", flat=True)
            )
        )
        now = timezone.now()
        available_forecast_indicators = sorted(
            set(
                forecasts.filter(
                    quality_status="VALID",
                    valid_at__gt=now,
                    value__isnull=False,
                ).values_list("indicator_code", flat=True)
            )
        )
        latest_observation = (
            observations.filter(
                quality_status="VALID",
                raw_value_numeric__isnull=False,
                dataset__data_class__in=("observed", "derived"),
                dataset__is_active=True,
            )
            .order_by("-dataset__retrieved_at", "-period_end", "-pk")
            .first()
        )
        last_ingestion = runs.order_by("-started_at", "-pk").first()
        last_successful_ingestion = (
            runs.filter(status__in=("SUCCEEDED", "PARTIAL"))
            .order_by("-completed_at", "-pk")
            .first()
        )
        failed_runs = runs.filter(status="FAILED")
        latest_failures = [
            {
                "id": run.pk,
                "source": run.source.source_name,
                "area": run.area.area_name,
                "operation": run.operation,
                "completed_at": (
                    run.completed_at.isoformat() if run.completed_at else None
                ),
                "error_code": run.error_code or None,
                "message": run.message,
            }
            for run in failed_runs.order_by("-started_at", "-pk")[:5]
        ]
        latest_retrieved_at = (
            latest_observation.retrieved_at or latest_observation.dataset.retrieved_at
            if latest_observation
            else None
        )
        invalid_observation_count = observations.filter(
            quality_status__in=("INVALID", "PENDING_REVIEW"),
            dataset__data_class__in=("observed", "derived"),
            dataset__is_active=True,
        ).count()
        freshness_counts = {
            status: sum(
                area["freshness_status"] == status for area in area_summaries
            )
            for status in ("FRESH", "STALE", "MISSING")
        }
        source_rows = [
            {
                "id": source.pk,
                "name": source.source_name,
                "owner": source.owner_name,
                "status": source.approval_status,
                "official_url": source.official_url,
                "licence_terms": source.licence_terms,
                "active_dataset_count": source.datasets.filter(
                    is_active=True,
                ).count(),
            }
            for source in sources.order_by("source_name", "pk")
        ]

        district_boundary_count = 0
        district_coverage_available = False
        try:
            latest_district_ts = (
                DistrictWeatherForecast.objects.order_by("-retrieved_at")
                .values_list("retrieved_at", flat=True)
                .first()
            )
            if latest_district_ts is not None:
                district_boundary_count = (
                    DistrictWeatherForecast.objects.filter(
                        retrieved_at=latest_district_ts,
                        valid_at__gt=now,
                        quality_status="VALID",
                        valid_sample_count__gte=MIN_VALID_SAMPLES,
                    )
                    .values("district_id")
                    .distinct()
                    .count()
                )
                district_coverage_available = district_boundary_count > 0
        except (ProgrammingError, OperationalError):
            district_boundary_count = 0
            district_coverage_available = False

        return Response(
            {
                "generated_at": now.isoformat(),
                "sources": source_rows,
                "available_indicators": available_indicators,
                "assessment_eligible_indicators": assessment_eligible_indicators,
                "available_forecast_indicators": available_forecast_indicators,
                "required_indicators": list(REQUIRED_INDICATORS),
                "areas": area_summaries,
                "area_count": len(area_summaries),
                "assessment_ready_area_count": sum(
                    area["assessment_ready"] for area in area_summaries
                ),
                "freshness": freshness_counts,
                "missing_indicator_counts": {
                    indicator: sum(
                        indicator in area["missing_indicators"]
                        for area in area_summaries
                    )
                    for indicator in REQUIRED_INDICATORS
                },
                "latest_observation_timestamp": (
                    latest_retrieved_at.isoformat() if latest_retrieved_at else None
                ),
                "latest_observation_period_end": (
                    latest_observation.period_end.isoformat()
                    if latest_observation
                    else None
                ),
                "last_ingestion": (
                    {
                        "id": last_ingestion.pk,
                        "status": last_ingestion.status,
                        "operation": last_ingestion.operation,
                        "source": last_ingestion.source.source_name,
                        "area": last_ingestion.area.area_name,
                        "started_at": last_ingestion.started_at.isoformat(),
                        "completed_at": (
                            last_ingestion.completed_at.isoformat()
                            if last_ingestion.completed_at
                            else None
                        ),
                        "records_created": last_ingestion.records_created,
                    }
                    if last_ingestion
                    else None
                ),
                "last_successful_ingestion": (
                    {
                        "id": last_successful_ingestion.pk,
                        "status": last_successful_ingestion.status,
                        "operation": last_successful_ingestion.operation,
                        "source": last_successful_ingestion.source.source_name,
                        "area": last_successful_ingestion.area.area_name,
                        "completed_at": (
                            last_successful_ingestion.completed_at.isoformat()
                            if last_successful_ingestion.completed_at
                            else None
                        ),
                        "records_created": last_successful_ingestion.records_created,
                    }
                    if last_successful_ingestion
                    else None
                ),
                "failed_ingestion_run_count": failed_runs.count(),
                "latest_failed_ingestion_runs": latest_failures,
                "invalid_observation_count": invalid_observation_count,
                "geographic_coverage": {
                    "area_count": len(area_summaries),
                    "point_area_count": sum(
                        area.latitude is not None and area.longitude is not None
                        for area in areas
                    ),
                    "district_boundary_count": district_boundary_count,
                    "district_coverage_available": district_coverage_available,
                },
            }
        )


class LocationsMonitoringView(APIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = [IsAuthenticated]

    def get(self, request):
        district_id = (request.query_params.get("district_id") or "").strip() or None
        try:
            payload = build_locations_monitoring_payload(selected_district_id=district_id)
        except (FileNotFoundError, json.JSONDecodeError):
            return Response(
                {
                    "error": {
                        "code": "DISTRICT_BOUNDARIES_UNAVAILABLE",
                        "message": "Uttar Pradesh district GeoJSON boundaries could not be loaded.",
                    }
                },
                status=503,
            )
        return Response(payload)


class LocationsWeatherRefreshView(APIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = [IsAuthenticated]

    def post(self, request):
        force = bool(request.data.get("force", True))
        try:
            result = refresh_locations_weather_safely(force=force)
        except DistrictForecastImportError as error:
            return Response(
                {
                    "error": {
                        "code": error.code,
                        "message": str(error),
                    }
                },
                status=503,
            )
        return Response(result)


class LocationsRadarView(APIView):
    authentication_classes = (SessionAuthentication,)
    permission_classes = [IsAuthenticated]

    def get(self, request):
        force_refresh = request.query_params.get("refresh") == "1"
        payload = get_rainviewer_radar_payload(force_refresh=force_refresh)
        return Response(payload)
