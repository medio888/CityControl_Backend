from django.urls import path

from apps.analytics.views import AnalyticsSummaryView, AuditLogListView

urlpatterns = [
    path("summary/", AnalyticsSummaryView.as_view(), name="analytics-summary"),
    path("audit-logs/", AuditLogListView.as_view(), name="audit-logs"),
]
