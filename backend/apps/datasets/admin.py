from django.contrib import admin

from .models import DataIngestionRun, DataSource, Dataset


@admin.register(DataIngestionRun)
class DataIngestionRunAdmin(admin.ModelAdmin):
    list_display = (
        "source",
        "area",
        "operation",
        "status",
        "started_at",
        "completed_at",
        "records_created",
    )
    list_filter = ("operation", "status", "source")
    search_fields = ("area__area_name", "source__source_name", "error_code")
    readonly_fields = tuple(
        field.name for field in DataIngestionRun._meta.fields
    )
    list_select_related = ("source", "area", "dataset")
    ordering = ("-started_at",)
    list_per_page = 50


@admin.register(DataSource)
class DataSourceAdmin(admin.ModelAdmin):
    list_display = ("source_name", "owner_name", "approval_status", "created_at")
    search_fields = ("source_name", "owner_name")
    list_filter = ("approval_status",)
    ordering = ("source_name",)
    readonly_fields = ("created_at",)


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = (
        "dataset_name",
        "source",
        "data_class",
        "spatial_resolution",
        "is_active",
        "retrieved_at",
    )
    search_fields = ("dataset_name", "source__source_name")
    list_filter = (
        "data_class",
        "is_active",
        "source",
        ("retrieved_at", admin.DateFieldListFilter),
    )
    ordering = ("-retrieved_at", "dataset_name")
    list_select_related = ("source",)