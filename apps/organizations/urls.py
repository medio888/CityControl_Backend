from django.urls import include, path
from rest_framework.routers import DefaultRouter

from apps.organizations.views import (
    DepartmentViewSet,
    OrganizationViewSet,
    StaffMembershipViewSet,
)

router = DefaultRouter()
router.register("organizations", OrganizationViewSet, basename="organization")
router.register("departments", DepartmentViewSet, basename="department")
router.register("memberships", StaffMembershipViewSet, basename="membership")

urlpatterns = [
    path("", include(router.urls)),
]
