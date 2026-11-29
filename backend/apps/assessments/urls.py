from django.urls import path

from .views import (
    AssessmentCollectionView,
    AssessmentDetailView,
    AssessmentExportView,
    AssessmentHistoryView,
    AssessmentRecommendationListView,
    DistrictAssessmentCollectionView,
    DistrictAssessmentDetailView,
    DistrictAssessmentExportView,
    DistrictAssessmentMetaView,
    DistrictAssessmentPreviewView,
    LatestAreaAssessmentView,
    RecommendationRuleListView,
)


urlpatterns = [
    path("assessments/", AssessmentCollectionView.as_view(), name="assessment-list"),
    path(
        "district-assessments/meta/",
        DistrictAssessmentMetaView.as_view(),
        name="district-assessment-meta",
    ),
    path(
        "district-assessments/preview/",
        DistrictAssessmentPreviewView.as_view(),
        name="district-assessment-preview",
    ),
    path(
        "district-assessments/",
        DistrictAssessmentCollectionView.as_view(),
        name="district-assessment-list",
    ),
    path(
        "district-assessments/<int:pk>/export/",
        DistrictAssessmentExportView.as_view(),
        name="district-assessment-export",
    ),
    path(
        "district-assessments/<int:pk>/",
        DistrictAssessmentDetailView.as_view(),
        name="district-assessment-detail",
    ),
    path(
        "assessments/recommendation-rules/",
        RecommendationRuleListView.as_view(),
        name="recommendation-rule-list",
    ),
    path(
        "assessments/<int:pk>/recommendations/",
        AssessmentRecommendationListView.as_view(),
        name="assessment-recommendations",
    ),
    path(
        "assessments/<int:pk>/export/",
        AssessmentExportView.as_view(),
        name="assessment-export",
    ),
    path("assessments/<int:pk>/", AssessmentDetailView.as_view(), name="assessment-detail"),
    path(
        "areas/<int:area_id>/assessments/",
        AssessmentHistoryView.as_view(),
        name="area-assessment-history",
    ),
    path(
        "areas/<int:area_id>/assessment/",
        LatestAreaAssessmentView.as_view(),
        name="area-latest-assessment",
    ),
]
