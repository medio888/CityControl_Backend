from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from apps.organizations.models import Department, Organization, StaffMembership
from apps.organizations.serializers import (
    DepartmentSerializer,
    OrganizationSerializer,
    StaffMembershipSerializer,
)
from common.permissions import IsAdminRole, IsStaffOrAdmin


class OrganizationViewSet(viewsets.ModelViewSet):
    serializer_class = OrganizationSerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "code"]

    def get_queryset(self):
        queryset = Organization.objects.all()

        user = self.request.user
        if not user.is_authenticated:
            return queryset.none()

        if user.role == "ADMIN" or user.is_superuser:
            return queryset

        return queryset.filter(is_active=True)

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]

        return [IsAuthenticated()]


class DepartmentViewSet(viewsets.ModelViewSet):
    serializer_class = DepartmentSerializer
    filterset_fields = ["organization", "is_active"]
    search_fields = ["name", "code"]

    def get_queryset(self):
        queryset = Department.objects.select_related("organization").all()

        user = self.request.user
        if not user.is_authenticated:
            return queryset.none()

        if user.role == "ADMIN" or user.is_superuser:
            return queryset

        return queryset.filter(
            is_active=True,
            organization__is_active=True,
        )

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]

        return [IsAuthenticated()]


class StaffMembershipViewSet(viewsets.ModelViewSet):
    serializer_class = StaffMembershipSerializer
    filterset_fields = ["department", "user", "is_head"]

    def get_queryset(self):
        queryset = StaffMembership.objects.select_related(
            "user",
            "department",
            "department__organization",
        )

        user = self.request.user

        if not user.is_authenticated:
            return queryset.none()

        if user.role == "ADMIN" or user.is_superuser:
            return queryset

        if user.role == "STAFF":
            return queryset.filter(user=user)

        return queryset.none()

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]

        return [IsStaffOrAdmin()]
