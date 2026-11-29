from django.urls import path

from .views import (
    AdminAreaListView,
    DataSourceAdminViewSet,
    DataSourceListView,
    DataReadinessView,
    DatasetAdminViewSet,
    DatasetListView,
    DistrictDemographicsRefreshView,
    DistrictDemographicsView,
    DistrictRiskView,
    ForecastRiskView,
    IndicatorObservationAdminViewSet,
    IndicatorObservationListView,
    LocationsMonitoringView,
    LocationsRadarView,
    LocationsWeatherRefreshView,
    WeatherDataView,
)

urlpatterns = [
    path("locations/monitoring/", LocationsMonitoringView.as_view(), name="locations-monitoring"),
    path("locations/monitoring/refresh/", LocationsWeatherRefreshView.as_view(), name="locations-monitoring-refresh"),
    path("locations/radar/", LocationsRadarView.as_view(), name="locations-radar"),
    path("weather/", WeatherDataView.as_view(), name="weather-data"),
    path(
        "forecast-risk/",
        ForecastRiskView.as_view(),
        name="forecast-risk-default",
    ),
    path(
        "forecast-risk/<int:area_id>/",
        ForecastRiskView.as_view(),
        name="forecast-risk",
    ),
    path("district-risk/", DistrictRiskView.as_view(), name="district-risk"),
    path(
        "district-demographics/",
        DistrictDemographicsView.as_view(),
        name="district-demographics",
    ),
    path(
        "admin/district-demographics/refresh/",
        DistrictDemographicsRefreshView.as_view(),
        name="admin-district-demographics-refresh",
    ),
    path(
        "data-readiness/",
        DataReadinessView.as_view(),
        name="data-readiness",
    ),
    path("admin/areas/", AdminAreaListView.as_view(), name="admin-area-list"),
    path("data-sources/", DataSourceListView.as_view(), name="data-source-list"),
    path("datasets/", DatasetListView.as_view(), name="dataset-list"),
    path(
        "observations/",
        IndicatorObservationListView.as_view(),
        name="indicator-observation-list",
    ),
    path(
        "admin/data-sources/",
        DataSourceAdminViewSet.as_view({"get": "list", "post": "create"}),
        name="admin-data-source-list",
    ),
    path(
        "admin/data-sources/<int:pk>/",
        DataSourceAdminViewSet.as_view(
            {"get": "retrieve", "put": "update", "patch": "partial_update"}
        ),
        name="admin-data-source-detail",
    ),
    path(
        "admin/datasets/",
        DatasetAdminViewSet.as_view({"get": "list", "post": "create"}),
        name="admin-dataset-list",
    ),
    path(
        "admin/datasets/<int:pk>/",
        DatasetAdminViewSet.as_view(
            {"get": "retrieve", "put": "update", "patch": "partial_update"}
        ),
        name="admin-dataset-detail",
    ),
    path(
        "admin/observations/",
        IndicatorObservationAdminViewSet.as_view({"get": "list", "post": "create"}),
        name="admin-observation-list",
    ),
    path(
        "admin/observations/<int:pk>/",
        IndicatorObservationAdminViewSet.as_view(
            {"get": "retrieve", "put": "update", "patch": "partial_update"}
        ),
        name="admin-observation-detail",
    ),
]
