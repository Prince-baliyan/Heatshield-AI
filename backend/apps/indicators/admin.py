from django.contrib import admin

from .models import (
    DistrictDemographicProfile,
    DistrictWeatherForecast,
    IndicatorObservation,
    WeatherForecast,
)


@admin.register(IndicatorObservation)
class IndicatorObservationAdmin(admin.ModelAdmin):
    list_display = (
        "area",
        "dataset",
        "indicator_code",
        "period_start",
        "period_end",
        "quality_status",
    )
    search_fields = (
        "indicator_code",
        "area__area_name",
        "area__city__name",
        "dataset__dataset_name",
        "dataset__source__source_name",
    )
    list_filter = (
        "quality_status",
        ("period_start", admin.DateFieldListFilter),
        ("period_end", admin.DateFieldListFilter),
    )
    ordering = ("-period_end", "indicator_code")
    list_select_related = ("area", "area__city", "dataset", "dataset__source")
    list_per_page = 50
    show_full_result_count = False
    date_hierarchy = "period_end"


@admin.register(WeatherForecast)
class WeatherForecastAdmin(admin.ModelAdmin):
    list_display = (
        "area",
        "indicator_code",
        "valid_at",
        "retrieved_at",
        "quality_status",
    )
    list_filter = (
        "indicator_code",
        "quality_status",
        ("valid_at", admin.DateFieldListFilter),
        ("retrieved_at", admin.DateFieldListFilter),
    )
    search_fields = ("area__area_name", "source_record_id", "source__source_name")
    list_select_related = ("area", "area__city", "source", "ingestion_run")
    readonly_fields = tuple(field.name for field in WeatherForecast._meta.fields)
    ordering = ("-retrieved_at", "valid_at")
    list_per_page = 50


@admin.register(DistrictWeatherForecast)
class DistrictWeatherForecastAdmin(admin.ModelAdmin):
    list_display = (
        "district_name",
        "indicator_code",
        "valid_at",
        "valid_sample_count",
        "sample_point_count",
        "quality_status",
        "retrieved_at",
    )
    list_filter = (
        "indicator_code",
        "quality_status",
        "spatial_method",
    )
    search_fields = ("district_name", "district_id", "source__source_name")
    readonly_fields = tuple(field.name for field in DistrictWeatherForecast._meta.fields)
    ordering = ("-retrieved_at", "district_name", "valid_at")
    list_per_page = 50


@admin.register(DistrictDemographicProfile)
class DistrictDemographicProfileAdmin(admin.ModelAdmin):
    list_display = (
        "district_name",
        "data_year",
        "status",
        "total_population",
        "population_density",
        "vulnerable_percentage",
        "retrieved_at",
    )
    list_filter = ("status", "data_year", "dataset_name")
    search_fields = ("district_name", "district_id", "source__source_name")
    readonly_fields = tuple(field.name for field in DistrictDemographicProfile._meta.fields)
    ordering = ("district_name", "-data_year")
    list_per_page = 50