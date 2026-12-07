from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.reports.views import (
    AssignmentHistoryListView,
    CategoryViewSet,
    ReportViewSet,
)

router = DefaultRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("reports", ReportViewSet, basename="report")

urlpatterns = [
    path("", include(router.urls)),
    path("assignments/", AssignmentHistoryListView.as_view(), name="assignment-list"),
]
