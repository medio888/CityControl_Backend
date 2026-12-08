from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
)

urlpatterns = [
    path("admin/", admin.site.urls),

    # Authentication
    path("api/v1/auth/", include("apps.accounts.urls")),

    # Organizations
    path("api/v1/", include("apps.organizations.urls")),

    # Reports
    path("api/v1/", include("apps.reports.urls")),

    # Comments
    path("api/v1/comments/", include("apps.comments.urls")),

    # Attachments
    path("api/v1/attachments/", include("apps.attachments.urls")),

    # Notifications
    path("api/v1/notifications/", include("apps.notifications.urls")),

    # Analytics
    path("api/v1/analytics/", include("apps.analytics.urls")),

    # API documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="schema"),
        name="swagger-ui",
    ),
]
