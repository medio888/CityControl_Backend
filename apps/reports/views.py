from django.contrib.auth import get_user_model
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.organizations.models import Department
from apps.reports.models import AssignmentHistory, Category, Report, ReportStatus
from apps.reports.serializers import (
    AssignmentHistorySerializer,
    AssignReportSerializer,
    CategorySerializer,
    ChangeStatusSerializer,
    ReportSerializer,
)
from apps.reports.services.workflow import (
    assign_report,
    change_report_status,
    create_report,
)
from common.permissions import (
    IsAdminRole,
    IsStaffOrAdmin,
    IsVerifiedResidentOrStaff,
)

User = get_user_model()


class CategoryViewSet(viewsets.ModelViewSet):
    queryset = Category.objects.select_related("default_department").all()
    serializer_class = CategorySerializer
    filterset_fields = ["is_active", "default_department"]
    search_fields = ["name", "slug"]

    def get_permissions(self):
        if self.action in ("create", "update", "partial_update", "destroy"):
            return [IsAdminRole()]
        return [IsAuthenticated()]


class ReportViewSet(viewsets.ModelViewSet):
    queryset = Report.objects.none()
    serializer_class = ReportSerializer
    permission_classes = [IsVerifiedResidentOrStaff]
    filterset_fields = ["status", "category", "department", "assignee"]
    search_fields = ["public_number", "title", "description", "address"]
    ordering_fields = ["created_at", "updated_at", "due_at", "status"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Report.objects.none()

        user = self.request.user

        qs = Report.objects.select_related(
            "author",
            "category",
            "department",
            "assignee",
        ).prefetch_related("status_history")

        if (
            user.role == "ADMIN"
            or user.is_superuser
            or getattr(user, "is_supervisor", False)
        ):
            return qs

        if user.role == "STAFF":
            dept_ids = user.memberships.values_list(
                "department_id",
                flat=True,
            )
            return qs.filter(
                Q(department_id__in=dept_ids)
                | Q(assignee=user)
                | Q(department__isnull=True)
            ).distinct()

        return qs.filter(author=user)

    def perform_create(self, serializer):
        report = create_report(
            self.request.user,
            serializer.validated_data,
        )
        serializer.instance = report

    @extend_schema(
        request=ChangeStatusSerializer,
        responses={200: ReportSerializer},
    )
    @action(detail=True, methods=["post"], url_path="status")
    def set_status(self, request, pk=None):
        report = self.get_object()

        serializer = ChangeStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["status"]
        user = request.user

        if user.role == "RESIDENT":
            allowed_resident = {
                (ReportStatus.NEEDS_INFO, ReportStatus.UNDER_REVIEW),
                (ReportStatus.RESOLVED, ReportStatus.CLOSED),
            }

            if (report.status, new_status) not in allowed_resident:
                raise PermissionDenied(
                    "Residents cannot perform this status transition."
                )

        try:
            updated = change_report_status(
                report=report,
                actor=user,
                new_status=new_status,
                comment=serializer.validated_data.get("comment", ""),
                rejection_reason=serializer.validated_data.get(
                    "rejection_reason",
                    "",
                ),
                resolution_note=serializer.validated_data.get(
                    "resolution_note",
                    "",
                ),
            )
        except ValueError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(ReportSerializer(updated).data)

    @extend_schema(
        request=AssignReportSerializer,
        responses={200: ReportSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="assign",
        permission_classes=[IsStaffOrAdmin],
    )
    def assign(self, request, pk=None):
        report = self.get_object()

        serializer = AssignReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        dept_id = serializer.validated_data.get("department")
        assignee_id = serializer.validated_data.get("assignee")

        department = (
            Department.objects.filter(id=dept_id).first()
            if dept_id
            else None
        )

        if dept_id and not department:
            return Response(
                {"error": "Department not found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assignee = (
            User.objects.filter(id=assignee_id).first()
            if assignee_id
            else None
        )

        if assignee_id and not assignee:
            return Response(
                {"error": "Assignee user not found."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            updated = assign_report(
                report=report,
                actor=request.user,
                department=department,
                assignee=assignee,
                note=serializer.validated_data.get("note", ""),
            )
        except ValueError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(ReportSerializer(updated).data)


class AssignmentHistoryListView(generics.ListAPIView):
    serializer_class = AssignmentHistorySerializer
    permission_classes = [IsStaffOrAdmin]
    filterset_fields = ["report", "department", "assignee"]
    queryset = AssignmentHistory.objects.select_related(
        "report",
        "department",
        "assignee",
        "assigned_by",
    ).all()
