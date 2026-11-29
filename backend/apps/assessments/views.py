import csv
import hashlib
import json
import logging
import re
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import DatabaseError, IntegrityError, transaction
from django.db.models import Case, IntegerField, Prefetch, Value, When
from django.http import HttpResponse
from django.template.loader import render_to_string
from rest_framework import status
from rest_framework.authentication import BasicAuthentication, SessionAuthentication
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.cities.models import Area
from .district_engine import (
    create_district_assessment,
    list_state_districts,
    preview_district_assessment,
)
from .engine import AssessmentConfigurationError, assess_area
from .models import (
    AssessmentIdempotencyRecord,
    AssessmentRun,
    DistrictAssessment,
    RecommendationRule,
)
from .serializers import (
    AssessmentRecommendationSerializer,
    AssessmentRunSerializer,
    CreateAssessmentSerializer,
    CreateDistrictAssessmentSerializer,
    DistrictAssessmentSerializer,
    RecommendationRuleSerializer,
    ordered_recommendation_queryset,
)


logger = logging.getLogger(__name__)
IDEMPOTENCY_KEY_PATTERN = re.compile(r"^[A-Za-z0-9._~:-]{1,128}$")


def _request_fingerprint(validated_data):
    canonical_payload = json.dumps(
        validated_data,
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    ).encode("utf-8")
    return hashlib.sha256(canonical_payload).hexdigest()


def _error(code, message, http_status, details=None):
    error = {"code": code, "message": message}
    if details is not None:
        error["details"] = details
    return Response({"error": error}, status=http_status)


def _assessment_queryset():
    return (
        AssessmentRun.objects.select_related("area", "area__city")
        .prefetch_related(
            "assessment_indicators__source_observation__dataset__source",
            Prefetch(
                "assessment_recommendations",
                queryset=ordered_recommendation_queryset(),
                to_attr="_ordered_assessment_recommendations",
            ),
        )
    )


class AssessmentPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class AssessmentAPIView(APIView):
    authentication_classes = (BasicAuthentication, SessionAuthentication)

    def paginated_response(self, queryset, request):
        paginator = AssessmentPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = AssessmentRunSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def handle_exception(self, exc):
        if isinstance(exc, DatabaseError):
            logger.exception("Database error while handling an assessment API request.")
            return _error(
                "DATABASE_UNAVAILABLE",
                "The assessment service is temporarily unavailable.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return super().handle_exception(exc)


class AssessmentCollectionView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        if request.user.is_staff or request.user.is_superuser:
            queryset = _assessment_queryset()
        else:
            queryset = _assessment_queryset().filter(user=request.user)
        area_id = request.query_params.get("area_id")
        if area_id is not None:
            if not area_id.isdecimal() or int(area_id) < 1:
                return _error(
                    "INVALID_AREA_ID",
                    "area_id must be a positive integer.",
                    status.HTTP_400_BAD_REQUEST,
                )
            queryset = queryset.filter(area_id=int(area_id))
        runs = queryset.order_by("-run_at", "-pk")
        return self.paginated_response(runs, request)

    def post(self, request):
        serializer = CreateAssessmentSerializer(data=request.data)
        if not serializer.is_valid():
            return _error(
                "INVALID_REQUEST",
                "Assessment request validation failed.",
                status.HTTP_400_BAD_REQUEST,
                serializer.errors,
            )
        idempotency_key = request.headers.get("Idempotency-Key")
        if idempotency_key is not None and not IDEMPOTENCY_KEY_PATTERN.fullmatch(
            idempotency_key
        ):
            return _error(
                "INVALID_IDEMPOTENCY_KEY",
                "Idempotency-Key must contain 1-128 URL-safe characters.",
                status.HTTP_400_BAD_REQUEST,
            )
        if idempotency_key is not None:
            idempotency_key = idempotency_key.lower()
        fingerprint = _request_fingerprint(serializer.validated_data)
        if idempotency_key is not None:
            existing_record = (
                AssessmentIdempotencyRecord.objects.select_related("assessment_run")
                .filter(user=request.user, key=idempotency_key)
                .first()
            )
            if existing_record is not None:
                return self._replay_or_conflict(existing_record, fingerprint)
        area = (
            Area.objects.select_related("city")
            .filter(
                pk=serializer.validated_data["area_id"],
                city__status="ACTIVE",
            )
            .first()
        )
        if area is None:
            return _error(
                "AREA_NOT_FOUND",
                "The requested area does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        try:
            if idempotency_key is None:
                run = assess_area(
                    area,
                    source=serializer.validated_data["source"],
                    scenario_id=serializer.validated_data.get("scenario"),
                    user=request.user,
                    assessment_mode=serializer.validated_data["assessment_mode"],
                    observation_date=serializer.validated_data.get("observation_date"),
                )
            else:
                with transaction.atomic():
                    run = assess_area(
                        area,
                        source=serializer.validated_data["source"],
                        scenario_id=serializer.validated_data.get("scenario"),
                        user=request.user,
                        assessment_mode=serializer.validated_data["assessment_mode"],
                        observation_date=serializer.validated_data.get("observation_date"),
                    )
                    AssessmentIdempotencyRecord.objects.create(
                        user=request.user,
                        key=idempotency_key,
                        request_fingerprint=fingerprint,
                        assessment_run=run,
                    )
        except AssessmentConfigurationError as error:
            return _error(
                "ASSESSMENT_NOT_AVAILABLE",
                str(error),
                status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        except ValidationError as error:
            if idempotency_key is not None:
                existing_record = (
                    AssessmentIdempotencyRecord.objects.select_related("assessment_run")
                    .filter(user=request.user, key=idempotency_key)
                    .first()
                )
                if existing_record is not None:
                    return self._replay_or_conflict(existing_record, fingerprint)
            return _error(
                "INVALID_ASSESSMENT",
                "The selected area or assessment inputs are invalid.",
                status.HTTP_400_BAD_REQUEST,
                error.message_dict if hasattr(error, "message_dict") else error.messages,
            )
        except IntegrityError:
            if idempotency_key is None:
                logger.exception("Integrity error while creating an assessment.")
                return _error(
                    "DATABASE_UNAVAILABLE",
                    "The assessment could not be saved.",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            existing_record = (
                AssessmentIdempotencyRecord.objects.select_related("assessment_run")
                .filter(user=request.user, key=idempotency_key)
                .first()
            )
            if existing_record is None:
                logger.exception("Integrity error while creating an assessment.")
                return _error(
                    "DATABASE_UNAVAILABLE",
                    "The assessment could not be saved.",
                    status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            return self._replay_or_conflict(existing_record, fingerprint)
        except DatabaseError:
            logger.exception("Database error while creating assessment.")
            return _error(
                "DATABASE_UNAVAILABLE",
                "The assessment could not be saved.",
                status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        run = _assessment_queryset().get(pk=run.pk)
        return Response(
            AssessmentRunSerializer(run).data,
            status=status.HTTP_201_CREATED,
        )

    def _replay_or_conflict(self, record, fingerprint):
        if record.request_fingerprint != fingerprint:
            return _error(
                "IDEMPOTENCY_KEY_REUSED",
                "This Idempotency-Key was already used with a different request.",
                status.HTTP_409_CONFLICT,
            )
        run = _assessment_queryset().get(pk=record.assessment_run_id)
        response = Response(AssessmentRunSerializer(run).data, status=status.HTTP_200_OK)
        response["Idempotency-Replayed"] = "true"
        return response


class AssessmentDetailView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, pk):
        queryset = _assessment_queryset()
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        run = queryset.filter(pk=pk).first()
        if run is None:
            return _error(
                "ASSESSMENT_NOT_FOUND",
                "The requested assessment does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        return Response(AssessmentRunSerializer(run).data)


class AssessmentRecommendationListView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, pk):
        queryset = AssessmentRun.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        run = queryset.filter(pk=pk).first()
        if run is None:
            return _error(
                "ASSESSMENT_NOT_FOUND",
                "The requested assessment does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        recommendations = ordered_recommendation_queryset().filter(assessment_run=run)
        return Response(
            {
                "assessment_id": run.pk,
                "results": AssessmentRecommendationSerializer(
                    recommendations,
                    many=True,
                ).data,
            }
        )


class AssessmentHistoryView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, area_id):
        if not Area.objects.filter(pk=area_id, city__status="ACTIVE").exists():
            return _error(
                "AREA_NOT_FOUND",
                "The requested area does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        queryset = _assessment_queryset().filter(area_id=area_id)
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        runs = queryset.order_by("-run_at", "-pk")
        return self.paginated_response(runs, request)


class LatestAreaAssessmentView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, area_id):
        area = Area.objects.filter(pk=area_id, city__status="ACTIVE").first()
        if area is None:
            return _error(
                "AREA_NOT_FOUND",
                "The requested area does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        queryset = _assessment_queryset().filter(area=area)
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        run = queryset.order_by("-run_at", "-pk").first()
        if run is None:
            return _error(
                "ASSESSMENT_NOT_FOUND",
                "No assessment exists for the requested area.",
                status.HTTP_404_NOT_FOUND,
            )
        return Response(AssessmentRunSerializer(run).data)


class RecommendationRuleListView(AssessmentAPIView):
    permission_classes = (AllowAny,)

    def get(self, request):
        rules = RecommendationRule.objects.filter(is_active=True).order_by(
            Case(
                When(priority="high", then=Value(0)),
                When(priority="medium", then=Value(1)),
                When(priority="low", then=Value(2)),
                default=Value(3),
                output_field=IntegerField(),
            ),
            "rule_code",
        )
        return Response(
            {"results": RecommendationRuleSerializer(rules, many=True).data}
        )


class AssessmentExportView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    @staticmethod
    def _csv_safe_cell(value):
        if value is None:
            return ""
        if isinstance(value, (int, float, Decimal)):
            return value
        text = str(value)
        stripped = text.lstrip()
        if stripped and stripped[0] in ("=", "+", "-", "@", "\t", "\r"):
            # Keep valid signed finite numbers unquoted; prefix potential spreadsheet formulas.
            try:
                parsed = Decimal(stripped)
                if parsed.is_finite():
                    return text
            except (InvalidOperation, ValueError):
                pass
            return f"'{text}"
        return text

    @classmethod
    def _write_csv_row(cls, writer, row):
        writer.writerow([cls._csv_safe_cell(cell) for cell in row])

    def perform_content_negotiation(self, request, force=False):
        from rest_framework.renderers import JSONRenderer
        return JSONRenderer(), "application/json"

    def get(self, request, pk):
        queryset = _assessment_queryset()
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        run = queryset.filter(pk=pk).first()
        if run is None:
            return _error(
                "ASSESSMENT_NOT_FOUND",
                "The requested assessment does not exist.",
                status.HTTP_404_NOT_FOUND,
            )

        export_format = request.query_params.get("format", "csv").lower()
        if export_format not in ("csv", "html", "pdf"):
            return _error(
                "INVALID_EXPORT_FORMAT",
                "Supported export formats are 'csv' and 'html'.",
                status.HTTP_400_BAD_REQUEST,
            )

        recommendations = getattr(
            run,
            "_ordered_assessment_recommendations",
            run.assessment_recommendations.all(),
        )

        if export_format == "csv":
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = (
                f'attachment; filename="heatshield-assessment-{run.pk}.csv"'
            )
            writer = csv.writer(response)

            self._write_csv_row(writer, ["# HeatShield AI — Assessment Report"])
            self._write_csv_row(writer, ["Assessment ID", run.pk])
            self._write_csv_row(writer, ["Area", run.area.area_name])
            self._write_csv_row(
                writer,
                [
                    "City",
                    f"{run.area.city.name}, {run.area.city.state_name} ({run.area.city.country_code})",
                ],
            )
            coords = (
                f"{run.area.latitude}, {run.area.longitude}"
                if run.area.latitude is not None
                else "Not stored"
            )
            self._write_csv_row(writer, ["Representative Coordinates", coords])
            self._write_csv_row(
                writer,
                ["Vulnerability Score", run.score if run.score is not None else "NOT CALCULATED"],
            )
            self._write_csv_row(
                writer,
                ["Risk Category", run.risk_category or "NOT CALCULATED"],
            )
            self._write_csv_row(writer, ["Status", run.status])
            self._write_csv_row(writer, ["Data Class", run.data_class])
            self._write_csv_row(
                writer,
                [
                    "Data Coverage (%)",
                    f"{run.data_coverage}%" if run.data_coverage is not None else "NOT AVAILABLE",
                ],
            )
            self._write_csv_row(writer, ["Assessment Timestamp", run.run_at.isoformat()])
            self._write_csv_row(writer, ["Method Version", run.method_version])
            self._write_csv_row(writer, ["Configuration Version", run.configuration_version])
            writer.writerow([])

            self._write_csv_row(writer, ["# Indicator Breakdown"])
            self._write_csv_row(
                writer,
                [
                    "Indicator Code",
                    "Input Numeric Value",
                    "Normalized Value",
                    "Weight",
                    "Contribution",
                    "Quality Status",
                    "Explanation",
                ],
            )
            for ind in run.assessment_indicators.all():
                val = (
                    ind.input_value_numeric
                    if ind.input_value_numeric is not None
                    else (ind.input_value_text or "NOT AVAILABLE")
                )
                self._write_csv_row(
                    writer,
                    [
                        ind.indicator_code,
                        val,
                        ind.normalized_value if ind.normalized_value is not None else "NOT CALCULATED",
                        ind.weight_used if ind.weight_used is not None else "NOT CALCULATED",
                        ind.contribution if ind.contribution is not None else "NOT CALCULATED",
                        ind.quality_status,
                        ind.explanation,
                    ],
                )
            writer.writerow([])

            self._write_csv_row(writer, ["# Action Recommendations"])
            self._write_csv_row(
                writer,
                [
                    "Priority",
                    "Rule Code",
                    "Title",
                    "Recommendation Guidance",
                    "Trigger Explanation",
                ],
            )
            for rec in recommendations:
                snapshot = rec.rule_snapshot if isinstance(rec.rule_snapshot, dict) else {}
                self._write_csv_row(
                    writer,
                    [
                        snapshot.get("priority", "—"),
                        snapshot.get("rule_code", "—"),
                        snapshot.get("title", "—"),
                        snapshot.get("recommendation_text", "—"),
                        rec.trigger_explanation or "—",
                    ],
                )
            writer.writerow([])

            self._write_csv_row(writer, ["# Disclaimers & Limitations"])
            for warning in run.assessment_warnings or []:
                self._write_csv_row(writer, ["Assessment Warning", warning])
            self._write_csv_row(
                writer,
                [
                    "Methodology Disclaimer",
                    "Provisional heat-impact decision-support demonstration. "
                    "Not scientifically validated for clinical diagnosis, casualty prediction, or emergency dispatch.",
                ],
            )
            self._write_csv_row(
                writer,
                [
                    "Geometry Limitation",
                    "Point markers represent populated-place coordinates only; "
                    "ward boundary polygons are neither stored nor invented.",
                ],
            )
            return response

        unit_by_code = {
            "AIR_TEMPERATURE": "°C",
            "APPARENT_TEMPERATURE": "°C",
            "RELATIVE_HUMIDITY": "%",
            "WIND_SPEED": "km/h",
        }
        sources_seen = []
        datasets_seen = []
        periods_seen = []
        retrieved_seen = []
        missing_or_stale = []
        indicators_context = []

        for ind in run.assessment_indicators.all():
            obs = ind.source_observation
            obs_unit = unit_by_code.get(ind.indicator_code, "")
            if ind.input_value_numeric is not None:
                num_str = f"{float(ind.input_value_numeric):g}"
                value_display = f"{num_str} {obs_unit}".strip()
            elif ind.input_value_text:
                value_display = ind.input_value_text
            else:
                value_display = "NOT AVAILABLE"

            if ind.quality_status != "VALID":
                missing_or_stale.append(f"{ind.indicator_code} ({ind.quality_status})")

            if obs is not None and obs.dataset_id:
                src_name = obs.dataset.source.source_name
                ds_name = obs.dataset.dataset_name
                period_str = (
                    f"{obs.period_start} to {obs.period_end}"
                    if obs.period_start and obs.period_end
                    else "Unspecified"
                )
                ret_dt = obs.retrieved_at or obs.dataset.retrieved_at
                ret_str = ret_dt.strftime("%Y-%m-%d %H:%M UTC") if ret_dt else "Not recorded"
                if src_name not in sources_seen:
                    sources_seen.append(src_name)
                if ds_name not in datasets_seen:
                    datasets_seen.append(ds_name)
                if period_str not in periods_seen:
                    periods_seen.append(period_str)
                if ret_str not in retrieved_seen:
                    retrieved_seen.append(ret_str)
            else:
                exp = ind.explanation or ""
                if " / " in exp and ": " in exp:
                    after_colon = exp.split(": ", 1)[1]
                    src_part = after_colon.split(";")[0]
                    if " / " in src_part:
                        s_name, d_name = src_part.split(" / ", 1)
                        if s_name.strip() and s_name.strip() not in sources_seen:
                            sources_seen.append(s_name.strip())
                        if d_name.strip() and d_name.strip() not in datasets_seen:
                            datasets_seen.append(d_name.strip())
                m_period = re.search(r"period\s+([^.]+)", exp)
                if m_period and m_period.group(1).strip() not in periods_seen:
                    periods_seen.append(m_period.group(1).strip())

            indicators_context.append(
                {
                    "code": ind.indicator_code,
                    "value": value_display,
                    "value_display": value_display,
                    "normalized_value": (
                        str(ind.normalized_value)
                        if ind.normalized_value is not None
                        else "NOT CALCULATED"
                    ),
                    "weight_used": (
                        str(ind.weight_used)
                        if ind.weight_used is not None
                        else "NOT CALCULATED"
                    ),
                    "contribution": (
                        str(ind.contribution)
                        if ind.contribution is not None
                        else "NOT CALCULATED"
                    ),
                    "quality_status": ind.quality_status,
                    "explanation": ind.explanation,
                }
            )

        recommendations_context = []
        for rec in recommendations:
            snapshot = rec.rule_snapshot if isinstance(rec.rule_snapshot, dict) else {}
            recommendations_context.append(
                {
                    "priority": str(snapshot.get("priority", "—")).upper(),
                    "title": snapshot.get("title", "—"),
                    "recommendation_text": snapshot.get("recommendation_text", "—"),
                    "trigger_explanation": rec.trigger_explanation or "—",
                }
            )

        is_insufficient = run.status == "INSUFFICIENT_DATA" or run.score is None
        warnings_list = list(run.assessment_warnings or [])

        html = render_to_string(
            "assessments/export_report.html",
            {
                "run": run,
                "area_name": run.area.area_name,
                "city_name": run.area.city.name,
                "state_name": run.area.city.state_name,
                "generated_at": run.run_at.strftime("%Y-%m-%d %H:%M UTC"),
                "score_display": f"{run.score:.2f}" if run.score is not None else "NOT CALCULATED",
                "risk_category_display": (
                    run.risk_category.replace("_", " ").title()
                    if run.risk_category
                    else "NOT CALCULATED"
                ),
                "category_is_provisional": bool(run.risk_category),
                "status_display": run.status.replace("_", " "),
                "is_insufficient": is_insufficient,
                "data_class": run.data_class,
                "data_class_display": (run.data_class or "unavailable").replace("_", " ").upper(),
                "is_illustrative": run.data_class == "illustrative",
                "coverage_display": (
                    f"{run.data_coverage}%" if run.data_coverage is not None else "NOT AVAILABLE"
                ),
                "indicators": indicators_context,
                "recommendations": recommendations_context,
                "warnings": warnings_list,
                "missing_or_stale_indicators": missing_or_stale,
                "provenance": {
                    "sources_display": ", ".join(sources_seen) if sources_seen else "No eligible source recorded",
                    "datasets_display": ", ".join(datasets_seen) if datasets_seen else "No eligible dataset recorded",
                    "periods_display": ", ".join(periods_seen) if periods_seen else "Unspecified",
                    "retrieved_display": ", ".join(retrieved_seen) if retrieved_seen else "Not recorded on stored observations",
                },
                "method_version": run.method_version,
                "configuration_version": run.configuration_version,
                "latitude_display": run.area.latitude if run.area.latitude is not None else "Not stored",
                "longitude_display": run.area.longitude if run.area.longitude is not None else "Not stored",
            },
        )
        return HttpResponse(html, content_type="text/html; charset=utf-8")


class DistrictAssessmentMetaView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        state_name = request.query_params.get("state", "Uttar Pradesh").strip()
        if state_name.lower() != "uttar pradesh":
            return _error(
                "UNSUPPORTED_STATE",
                "Only Uttar Pradesh districts are configured.",
                status.HTTP_404_NOT_FOUND,
            )
        return Response(list_state_districts(state_name))


class DistrictAssessmentPreviewView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        district_id = (request.query_params.get("district_id") or "").strip()
        if not district_id:
            return _error(
                "MISSING_DISTRICT_ID",
                "district_id query parameter is required.",
                status.HTTP_400_BAD_REQUEST,
            )
        raw_horizon = request.query_params.get("horizon", "24")
        if raw_horizon not in {"24", "48", "72"}:
            return _error(
                "INVALID_HORIZON",
                "horizon must be 24, 48, or 72.",
                status.HTTP_400_BAD_REQUEST,
            )
        try:
            payload = preview_district_assessment(district_id, horizon_hours=int(raw_horizon))
        except ValueError as error:
            return _error("DISTRICT_NOT_FOUND", str(error), status.HTTP_404_NOT_FOUND)
        return Response(payload)


class DistrictAssessmentCollectionView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request):
        queryset = DistrictAssessment.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        district_id = (request.query_params.get("district_id") or "").strip()
        if district_id:
            queryset = queryset.filter(district_id=district_id)
        paginator = AssessmentPagination()
        page = paginator.paginate_queryset(queryset.order_by("-run_at", "-pk"), request, view=self)
        serializer = DistrictAssessmentSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def post(self, request):
        serializer = CreateDistrictAssessmentSerializer(data=request.data)
        if not serializer.is_valid():
            return _error(
                "INVALID_REQUEST",
                "District assessment request validation failed.",
                status.HTTP_400_BAD_REQUEST,
                serializer.errors,
            )
        data = serializer.validated_data
        try:
            run = create_district_assessment(
                district_id=data["district_id"],
                user=request.user,
                assessment_mode=data["assessment_mode"],
                horizon_hours=int(data.get("horizon_hours") or 24),
                observation_date=data.get("observation_date"),
            )
        except ValueError as error:
            return _error("DISTRICT_NOT_FOUND", str(error), status.HTTP_404_NOT_FOUND)
        return Response(
            DistrictAssessmentSerializer(run).data,
            status=status.HTTP_201_CREATED,
        )


class DistrictAssessmentDetailView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def get(self, request, pk):
        queryset = DistrictAssessment.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        run = queryset.filter(pk=pk).first()
        if run is None:
            return _error(
                "DISTRICT_ASSESSMENT_NOT_FOUND",
                "The requested district assessment does not exist.",
                status.HTTP_404_NOT_FOUND,
            )
        return Response(DistrictAssessmentSerializer(run).data)


class DistrictAssessmentExportView(AssessmentAPIView):
    permission_classes = (IsAuthenticated,)

    def perform_content_negotiation(self, request, force=False):
        from rest_framework.renderers import JSONRenderer
        return JSONRenderer(), "application/json"

    def get(self, request, pk):
        queryset = DistrictAssessment.objects.all()
        if not (request.user.is_staff or request.user.is_superuser):
            queryset = queryset.filter(user=request.user)
        run = queryset.filter(pk=pk).first()
        if run is None:
            return _error(
                "DISTRICT_ASSESSMENT_NOT_FOUND",
                "The requested district assessment does not exist.",
                status.HTTP_404_NOT_FOUND,
            )

        export_format = request.query_params.get("format", "csv").lower()
        if export_format not in ("csv", "html", "pdf"):
            return _error(
                "INVALID_EXPORT_FORMAT",
                "Supported export formats are 'csv' and 'html'.",
                status.HTTP_400_BAD_REQUEST,
            )

        payload = DistrictAssessmentSerializer(run).data
        hz = payload["environmental_heat_hazard"]
        hv = payload["human_vulnerability"]
        is_insufficient = run.status == "INSUFFICIENT_DATA"

        if export_format == "csv":
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = (
                f'attachment; filename="heatshield-district-assessment-{run.pk}.csv"'
            )
            writer = csv.writer(response)
            write = AssessmentExportView._write_csv_row
            write(writer, ["# HeatShield AI — Statewide District Assessment Report"])
            write(writer, ["District Assessment ID", run.pk])
            write(writer, ["State", run.state_name])
            write(writer, ["District", run.district_name])
            write(writer, ["ADM2 ID", run.district_id])
            write(writer, ["Mode", run.assessment_mode])
            write(writer, ["Status", run.status])
            write(writer, ["Data Class", run.data_class])
            write(writer, ["Heat Hazard Risk Zone", hz["risk_zone"] if not is_insufficient else "NOT CALCULATED"])
            write(writer, ["Heat Hazard Category", hz["risk_category"] if not is_insufficient else "NOT CALCULATED"])
            write(writer, ["Air Temperature (C)", hz["temperature_c"] if hz["temperature_c"] is not None else "NOT AVAILABLE"])
            write(writer, ["Apparent Temperature (C)", hz["apparent_temperature_c"] if hz["apparent_temperature_c"] is not None else "NOT AVAILABLE"])
            write(writer, ["Relative Humidity (%)", hz["relative_humidity_percent"] if hz["relative_humidity_percent"] is not None else "NOT AVAILABLE"])
            write(writer, ["Wind Speed (km/h)", hz["wind_speed_kmh"] if hz["wind_speed_kmh"] is not None else "NOT AVAILABLE"])
            write(writer, ["Heat Index NWS (C)", hz["heat_index_c"] if hz["heat_index_c"] is not None else "NOT CALCULATED"])
            write(writer, ["Weather Source", hz["weather_source"] or "Unavailable"])
            write(writer, ["WorldPop Status", hv["status"]])
            write(writer, ["Total Population", hv["total_population"] if hv["total_population"] is not None else "NO DATA"])
            write(writer, ["Population Density (/km2)", hv["population_density"] if hv["population_density"] is not None else "NO DATA"])
            write(writer, ["Separation Note", hv["separation_note"]])
            return response

        def fmt_num(val, suffix="", decimals=1):
            if val is None:
                return "NOT AVAILABLE"
            return f"{float(val):.{decimals}f}{suffix}"

        def fmt_pop(val):
            if val is None:
                return "NO DATA"
            return f"{round(float(val)):,}"

        readiness_blocker = (
            payload["readiness_details"].get("blocker")
            if isinstance(payload.get("readiness_details"), dict)
            else None
        ) or "Required verified observations or samples were unavailable."

        mode_extra = (
            f" ({run.horizon_hours}h)"
            if run.horizon_hours
            else f" ({run.observation_date})"
            if run.observation_date
            else ""
        )
        html = render_to_string(
            "assessments/district_export_report.html",
            {
                "run": run,
                "mode_display": f"{run.assessment_mode}{mode_extra}",
                "generated_at": run.run_at.strftime("%Y-%m-%d %H:%M UTC"),
                "is_insufficient": is_insufficient,
                "readiness_blocker": readiness_blocker,
                "risk_display": (
                    f"{hz['risk_zone']} — {hz['risk_category']}"
                    if not is_insufficient
                    else "NOT CALCULATED"
                ),
                "heat_index_display": (
                    f"{float(hz['heat_index_c']):.1f} °C"
                    if hz["heat_index_c"] is not None
                    else "NOT CALCULATED"
                ),
                "data_class_display": (run.data_class or "unavailable").replace("_", " ").upper(),
                "coverage_display": (
                    f"{run.data_coverage}%" if run.data_coverage is not None else "0%"
                ),
                "temp_display": fmt_num(hz["temperature_c"], " °C"),
                "apparent_display": fmt_num(hz["apparent_temperature_c"], " °C"),
                "humidity_display": fmt_num(hz["relative_humidity_percent"], "%"),
                "wind_display": fmt_num(hz["wind_speed_kmh"], " km/h"),
                "weather_source_display": hz["weather_source"] or "Unavailable",
                "weather_timestamp_display": hz["weather_timestamp"] or "Unavailable",
                "weather_retrieved_display": hz["weather_retrieved_at"] or "Unavailable",
                "spatial_display": f"{hz['spatial_method'] or '—'} ({hz['valid_sample_count']}/{hz['sample_point_count']} pts)",
                "demo_year": hv.get("data_year") or 2025,
                "demo_status": hv["status"],
                "total_pop_display": fmt_pop(hv["total_population"]),
                "pop_density_display": (
                    f"{round(float(hv['population_density'])):,} /km²"
                    if hv["population_density"] is not None
                    else "NO DATA"
                ),
                "children_display": (
                    f"{fmt_pop(hv['children_population'])} ({hv['children_percentage']}%)"
                    if hv["children_population"] is not None
                    else "NO DATA"
                ),
                "working_display": (
                    f"{fmt_pop(hv['working_age_population'])} ({hv['working_age_percentage']}%)"
                    if hv["working_age_population"] is not None
                    else "NO DATA"
                ),
                "elderly_display": (
                    f"{fmt_pop(hv['elderly_population'])} ({hv['elderly_percentage']}%)"
                    if hv["elderly_population"] is not None
                    else "NO DATA"
                ),
                "vulnerable_display": (
                    f"{hv['vulnerable_percentage']}%"
                    if hv["vulnerable_percentage"] is not None
                    else "NO DATA"
                ),
                "demo_source_display": f"{hv['source']} · Retrieved: {hv['retrieved_at'] or 'Unavailable'}",
                "separation_note": hv["separation_note"],
                "recommendations": payload["recommendations"],
                "warnings": payload["warnings"],
            },
        )
        return HttpResponse(html, content_type="text/html; charset=utf-8")
