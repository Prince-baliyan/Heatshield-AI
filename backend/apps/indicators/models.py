from django.core.exceptions import ValidationError
from django.db import models

from apps.cities.models import Area
from apps.datasets.models import Dataset


def is_city_level_resolution(spatial_resolution: str) -> bool:
    normalized = spatial_resolution.strip().lower().replace("-", "_").replace(" ", "_")
    return (
        normalized == "city"
        or "city_level" in normalized
        or "city_wide" in normalized
        or "citywide" in normalized
    )


def is_ward_level_resolution(spatial_resolution: str) -> bool:
    normalized = spatial_resolution.strip().lower().replace("-", "_").replace(" ", "_")
    return (
        normalized == "ward"
        or "ward_level" in normalized
        or "ward_wide" in normalized
    )


def validate_observation_area_resolution(area: Area, dataset: Dataset) -> None:
    if is_city_level_resolution(dataset.spatial_resolution) and area.area_type != "city":
        raise ValidationError(
            {
                "area": (
                    "City-level observations may only be attached "
                    "to an Area with area_type='city'."
                )
            }
        )
    if is_ward_level_resolution(dataset.spatial_resolution) and area.area_type != "ward":
        raise ValidationError(
            {
                "area": (
                    "Ward-level observations may only be attached "
                    "to an Area with area_type='ward'."
                )
            }
        )


class IndicatorObservation(models.Model):
    QUALITY_STATUS_CHOICES = (
        ("VALID", "Valid"),
        ("MISSING", "Missing"),
        ("INVALID", "Invalid"),
        ("STALE", "Stale"),
        ("LOW_CONFIDENCE", "Low confidence"),
        ("NOT_APPLICABLE", "Not applicable"),
        ("PENDING_REVIEW", "Pending review"),
    )

    area = models.ForeignKey(
        Area,
        on_delete=models.PROTECT,
        related_name="indicator_observations",
    )
    dataset = models.ForeignKey(
        Dataset,
        on_delete=models.PROTECT,
        related_name="indicator_observations",
    )
    indicator_code = models.CharField(max_length=100)
    period_start = models.DateField()
    period_end = models.DateField()
    source_record_id = models.CharField(max_length=255, null=True, blank=True)
    retrieved_at = models.DateTimeField(null=True, blank=True)
    raw_value_numeric = models.DecimalField(
        max_digits=16,
        decimal_places=6,
        null=True,
        blank=True,
    )
    raw_value_text = models.TextField(null=True, blank=True)
    raw_unit = models.CharField(max_length=60, null=True, blank=True)
    quality_status = models.CharField(
        max_length=30,
        choices=QUALITY_STATUS_CHOICES,
    )
    notes = models.TextField(null=True, blank=True)

    class Meta:
        db_table = "indicator_observations"
        indexes = [
            models.Index(
                fields=("area", "indicator_code"),
                name="ix_observation_area_code",
            )
        ]
        constraints = [
            models.UniqueConstraint(
                fields=(
                    "area",
                    "dataset",
                    "indicator_code",
                    "period_start",
                    "period_end",
                ),
                name="uq_obs_area_dataset_period",
            )
        ]
        ordering = ("-period_end", "indicator_code")

    def _validate_spatial_assignment(self):
        area = getattr(self, "area", None)
        dataset = getattr(self, "dataset", None)
        if area is None or dataset is None:
            return
        validate_observation_area_resolution(area, dataset)

    def clean(self):
        super().clean()
        self.indicator_code = (self.indicator_code or "").strip()
        if self.source_record_id is not None:
            self.source_record_id = self.source_record_id.strip() or None
        if not self.indicator_code:
            raise ValidationError(
                {"indicator_code": "Indicator code is required."}
            )
        if (
            self.period_start is not None
            and self.period_end is not None
            and self.period_end < self.period_start
        ):
            raise ValidationError(
                {"period_end": "Period end cannot precede period start."}
            )
        if self.raw_value_text is not None:
            self.raw_value_text = self.raw_value_text.strip() or None
        self._validate_spatial_assignment()
        if self.dataset_id:
            if not self.dataset.is_active:
                raise ValidationError(
                    {"dataset": "Observations require an active dataset."}
                )
            if self.dataset.source.approval_status.strip().upper() != "APPROVED":
                raise ValidationError(
                    {
                        "dataset": (
                            "Observations require a dataset linked to an approved source."
                        )
                    }
                )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.indicator_code} at {self.area.area_name}"


class WeatherForecast(models.Model):
    QUALITY_STATUS_CHOICES = (
        ("VALID", "Valid"),
        ("MISSING", "Missing"),
        ("INVALID", "Invalid"),
        ("STALE", "Stale"),
    )

    area = models.ForeignKey(
        Area,
        on_delete=models.PROTECT,
        related_name="weather_forecasts",
    )
    source = models.ForeignKey(
        "datasets.DataSource",
        on_delete=models.PROTECT,
        related_name="weather_forecasts",
    )
    ingestion_run = models.ForeignKey(
        "datasets.DataIngestionRun",
        on_delete=models.SET_NULL,
        related_name="weather_forecasts",
        null=True,
        blank=True,
    )
    indicator_code = models.CharField(max_length=100)
    value = models.DecimalField(
        max_digits=16,
        decimal_places=6,
        null=True,
        blank=True,
    )
    unit = models.CharField(max_length=60)
    valid_at = models.DateTimeField()
    retrieved_at = models.DateTimeField()
    source_record_id = models.CharField(max_length=255)
    spatial_resolution = models.CharField(max_length=200)
    quality_status = models.CharField(
        max_length=20,
        choices=QUALITY_STATUS_CHOICES,
    )
    transformation_notes = models.TextField(blank=True)

    class Meta:
        db_table = "weather_forecasts"
        indexes = [
            models.Index(
                fields=("area", "indicator_code", "valid_at"),
                name="ix_forecast_area_code_time",
            ),
            models.Index(
                fields=("source", "retrieved_at"),
                name="ix_forecast_source_retrieved",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=(
                    "area",
                    "source",
                    "indicator_code",
                    "valid_at",
                    "retrieved_at",
                ),
                name="uq_forecast_source_valid",
            )
        ]
        ordering = ("valid_at", "indicator_code")

    def clean(self):
        super().clean()
        self.indicator_code = (self.indicator_code or "").strip()
        self.unit = (self.unit or "").strip()
        self.source_record_id = (self.source_record_id or "").strip()
        self.spatial_resolution = (self.spatial_resolution or "").strip()
        if not self.indicator_code:
            raise ValidationError(
                {"indicator_code": "Forecast indicator code is required."}
            )
        if not self.unit:
            raise ValidationError({"unit": "Forecast unit is required."})
        if not self.source_record_id:
            raise ValidationError(
                {"source_record_id": "Forecast source record ID is required."}
            )
        if not self.spatial_resolution:
            raise ValidationError(
                {"spatial_resolution": "Forecast spatial resolution is required."}
            )
        if self.value is None and self.quality_status == "VALID":
            raise ValidationError(
                {"quality_status": "A valid forecast requires a numeric value."}
            )
        if self.value is not None and self.quality_status in {"MISSING", "INVALID"}:
            raise ValidationError(
                {"quality_status": "A missing or invalid forecast cannot have a value."}
            )
        if self.value is not None and not self.value.is_finite():
            raise ValidationError({"value": "Forecast value must be finite."})
        if self.ingestion_run_id and self.ingestion_run.operation != "forecast":
            raise ValidationError(
                {"ingestion_run": "Forecast records require a forecast ingestion run."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.indicator_code} forecast for {self.valid_at.isoformat()}"


class DistrictWeatherForecast(models.Model):
    """Spatially sampled district-level weather forecast aggregated from interior grid points."""

    district_id = models.CharField(max_length=64)
    district_name = models.CharField(max_length=150)
    source = models.ForeignKey(
        "datasets.DataSource",
        on_delete=models.PROTECT,
        related_name="district_weather_forecasts",
    )
    indicator_code = models.CharField(max_length=100)
    value = models.DecimalField(
        max_digits=16,
        decimal_places=6,
        null=True,
        blank=True,
    )
    unit = models.CharField(max_length=60)
    valid_at = models.DateTimeField()
    retrieved_at = models.DateTimeField()
    sample_point_count = models.PositiveIntegerField(default=0)
    valid_sample_count = models.PositiveIntegerField(default=0)
    spatial_method = models.CharField(max_length=120)
    sample_coordinates = models.JSONField(default=list, blank=True)
    source_record_id = models.CharField(max_length=255)
    quality_status = models.CharField(
        max_length=20,
        choices=WeatherForecast.QUALITY_STATUS_CHOICES,
    )
    transformation_notes = models.TextField(blank=True)

    class Meta:
        db_table = "district_weather_forecasts"
        indexes = [
            models.Index(
                fields=("district_id", "indicator_code", "valid_at"),
                name="ix_dist_forecast_code_time",
            ),
            models.Index(
                fields=("source", "retrieved_at"),
                name="ix_dist_forecast_src_ret",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=(
                    "district_id",
                    "source",
                    "indicator_code",
                    "valid_at",
                    "retrieved_at",
                ),
                name="uq_dist_forecast_source_valid",
            )
        ]
        ordering = ("district_name", "valid_at", "indicator_code")

    def clean(self):
        super().clean()
        self.district_id = (self.district_id or "").strip()
        self.district_name = (self.district_name or "").strip()
        self.indicator_code = (self.indicator_code or "").strip()
        self.unit = (self.unit or "").strip()
        self.spatial_method = (self.spatial_method or "").strip()
        self.source_record_id = (self.source_record_id or "").strip()
        if not self.district_id or not self.district_name:
            raise ValidationError(
                {"district_id": "District ID and name are required."}
            )
        if not self.indicator_code or not self.unit or not self.source_record_id:
            raise ValidationError(
                {"indicator_code": "Forecast indicator code, unit, and source record ID are required."}
            )
        if self.value is None and self.quality_status == "VALID":
            raise ValidationError(
                {"quality_status": "A valid district forecast requires a numeric value."}
            )
        if self.value is not None and self.quality_status in {"MISSING", "INVALID"}:
            raise ValidationError(
                {"quality_status": "A missing or invalid district forecast cannot have a value."}
            )
        if self.value is not None and not self.value.is_finite():
            raise ValidationError({"value": "District forecast value must be finite."})

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.district_name} {self.indicator_code} at {self.valid_at.isoformat()}"


class DistrictDemographicProfile(models.Model):
    """Persisted WorldPop modelled demographic and age-vulnerability estimates per ADM2 district."""

    STATUS_CHOICES = (
        ("AVAILABLE", "Available"),
        ("FAILED", "Failed"),
        ("PENDING", "Pending"),
    )

    district_id = models.CharField(max_length=64)
    district_name = models.CharField(max_length=150)
    source = models.ForeignKey(
        "datasets.DataSource",
        on_delete=models.PROTECT,
        related_name="district_demographics",
    )
    dataset_name = models.CharField(max_length=120, default="Global2 R2025A")
    data_year = models.PositiveIntegerField(default=2025)
    spatial_resolution = models.CharField(
        max_length=120,
        default="approximately 100m source grid",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="PENDING",
    )
    total_population = models.DecimalField(
        max_digits=16, decimal_places=2, null=True, blank=True
    )
    area_km2 = models.DecimalField(
        max_digits=14, decimal_places=4, null=True, blank=True
    )
    population_density = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    children_population = models.DecimalField(
        max_digits=16, decimal_places=2, null=True, blank=True
    )
    working_age_population = models.DecimalField(
        max_digits=16, decimal_places=2, null=True, blank=True
    )
    elderly_population = models.DecimalField(
        max_digits=16, decimal_places=2, null=True, blank=True
    )
    children_percentage = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    working_age_percentage = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    elderly_percentage = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    vulnerable_percentage = models.DecimalField(
        max_digits=7, decimal_places=2, null=True, blank=True
    )
    agesex_coverage = models.DecimalField(
        max_digits=7, decimal_places=4, null=True, blank=True
    )
    age_sum_difference = models.DecimalField(
        max_digits=14, decimal_places=2, null=True, blank=True
    )
    band_breakdown = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True)
    retrieved_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "district_demographic_profiles"
        indexes = [
            models.Index(
                fields=("district_id", "data_year"),
                name="ix_dist_demo_id_year",
            ),
            models.Index(
                fields=("status", "data_year"),
                name="ix_dist_demo_status_year",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=("district_id", "source", "data_year"),
                name="uq_dist_demo_source_year",
            )
        ]
        ordering = ("district_name", "-data_year")

    def clean(self):
        super().clean()
        self.district_id = (self.district_id or "").strip()
        self.district_name = (self.district_name or "").strip()
        if not self.district_id or not self.district_name:
            raise ValidationError(
                {"district_id": "District ID and name are required."}
            )
        if self.status == "AVAILABLE" and (
            self.total_population is None or self.population_density is None
        ):
            raise ValidationError(
                {"status": "Available demographic profiles require population and density."}
            )
        if self.status in {"FAILED", "PENDING"} and self.total_population is not None:
            raise ValidationError(
                {"status": "Failed or pending profiles must not store fabricated population values."}
            )

    def save(self, *args, **kwargs):
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.district_name} ({self.data_year}, {self.status})"
