from rest_framework import viewsets
from rest_framework.permissions import IsAuthenticated

from apps.organizations.models import Department, Organization, StaffMembership
from apps.organizations.serializers import (
    DepartmentSerializer,
    OrganizationSerializer,
    StaffMembershipSerializer,
)
from common.permissions import IsAdminRole


class OrganizationViewSet(viewsets.ModelViewSet):
    queryset = Organization.objects.all()
    serializer_class = OrganizationSerializer
    filterset_fields = ["is_active"]
    search_fields = ["name", "code"]

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]
        return [IsAuthenticated()]


class DepartmentViewSet(viewsets.ModelViewSet):
    queryset = Department.objects.select_related("organization").all()
    serializer_class = DepartmentSerializer
    filterset_fields = ["organization", "is_active"]
    search_fields = ["name", "code"]

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]
        return [IsAuthenticated()]


class StaffMembershipViewSet(viewsets.ModelViewSet):
    queryset = StaffMembership.objects.select_related("user", "department").all()
    serializer_class = StaffMembershipSerializer
    filterset_fields = ["department", "user", "is_head"]

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]
        return [IsAuthenticated()]
