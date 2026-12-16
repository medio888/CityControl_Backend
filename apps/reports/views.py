from django.contrib.auth import get_user_model
from django.db.models import Q
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.organizations.models import Department
from apps.reports.models import (
    AssignmentHistory,
    Category,
    Report,
    ReportStatus,
)
from apps.reports.serializers import (
    AssignmentHistorySerializer,
    AssignReportSerializer,
    CategorySerializer,
    ChangeStatusSerializer,
    ReportSerializer,
)
from apps.reports.services.workflow import (
    UNSET,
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
    queryset = Category.objects.select_related(
        "default_department",
        "default_department__organization",
    ).all()

    serializer_class = CategorySerializer

    filter_backends = [
        DjangoFilterBackend,
        SearchFilter,
        OrderingFilter,
    ]

    filterset_fields = [
        "is_active",
        "default_department",
    ]

    search_fields = [
        "name",
        "slug",
        "description",
    ]

    ordering_fields = [
        "name",
        "sla_hours",
    ]

    ordering = ["name"]

    def get_queryset(self):
        queryset = super().get_queryset()

        if (
            self.request.user.role != "ADMIN"
            and not self.request.user.is_superuser
        ):
            queryset = queryset.filter(is_active=True)

        return queryset

    def get_permissions(self):
        if self.action in (
            "create",
            "update",
            "partial_update",
            "destroy",
        ):
            return [IsAdminRole()]

        return [IsAuthenticated()]


class ReportViewSet(viewsets.ModelViewSet):
    queryset = Report.objects.none()
    serializer_class = ReportSerializer
    permission_classes = [IsVerifiedResidentOrStaff]

    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "head",
        "options",
    ]

    filter_backends = [
        DjangoFilterBackend,
        SearchFilter,
        OrderingFilter,
    ]

    filterset_fields = [
        "status",
        "category",
        "department",
        "assignee",
    ]

    search_fields = [
        "public_number",
        "title",
        "description",
        "address",
    ]

    ordering_fields = [
        "created_at",
        "updated_at",
        "due_at",
        "status",
    ]

    ordering = ["-created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Report.objects.none()

        user = self.request.user

        queryset = Report.objects.select_related(
            "author",
            "category",
            "department",
            "department__organization",
            "assignee",
        ).prefetch_related(
            "status_history",
        )

        if (
            user.role == "ADMIN"
            or user.is_superuser
        ):
            return queryset

        if user.role == "STAFF":
            memberships = user.memberships.select_related(
                "department",
            )

            department_ids = list(
                memberships.values_list(
                    "department_id",
                    flat=True,
                )
            )

            is_department_head = memberships.filter(
                is_head=True,
            ).exists()

            visibility = (
                Q(department_id__in=department_ids)
                | Q(assignee=user)
            )

            if is_department_head:
                visibility |= Q(department__isnull=True)

            return queryset.filter(visibility).distinct()

        return queryset.filter(author=user)

    def perform_create(self, serializer):
        report = create_report(
            self.request.user,
            serializer.validated_data,
        )

        serializer.instance = report

    def update(self, request, *args, **kwargs):
        report = self.get_object()
        user = request.user

        if user.role == "ADMIN" or user.is_superuser:
            return super().update(request, *args, **kwargs)

        if user.role != "RESIDENT":
            raise PermissionDenied(
                "Staff members cannot edit reports through this endpoint."
            )

        if report.author_id != user.id:
            raise PermissionDenied(
                "You can only edit your own reports."
            )

        editable_statuses = {
            ReportStatus.NEW,
            ReportStatus.UNDER_REVIEW,
            ReportStatus.NEEDS_INFO,
            ReportStatus.ASSIGNED,
        }

        if report.status not in editable_statuses:
            raise PermissionDenied(
                "This report can no longer be edited."
            )

        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return self.update(request, *args, **kwargs)

    @extend_schema(
        request=ChangeStatusSerializer,
        responses={200: ReportSerializer},
    )
    @action(
        detail=True,
        methods=["post"],
        url_path="status",
    )
    def set_status(self, request, pk=None):
        report = self.get_object()

        serializer = ChangeStatusSerializer(
            data=request.data,
        )

        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["status"]
        user = request.user

        if user.role == "RESIDENT":
            allowed_resident_transitions = {
                (
                    ReportStatus.NEEDS_INFO,
                    ReportStatus.UNDER_REVIEW,
                ),
                (
                    ReportStatus.RESOLVED,
                    ReportStatus.CLOSED,
                ),
            }

            if (
                report.author_id != user.id
                or (
                    report.status,
                    new_status,
                ) not in allowed_resident_transitions
            ):
                raise PermissionDenied(
                    "Residents cannot perform this status transition."
                )

        elif user.role == "STAFF":
            if report.department_id is None:
                is_head = user.memberships.filter(
                    is_head=True,
                ).exists()

                if not is_head:
                    raise PermissionDenied(
                        "Only department heads can process unassigned reports."
                    )

            elif not (
                user.memberships.filter(
                    department_id=report.department_id,
                ).exists()
                or report.assignee_id == user.id
            ):
                raise PermissionDenied(
                    "You cannot change this report's status."
                )

        try:
            updated = change_report_status(
                report=report,
                actor=user,
                new_status=new_status,
                comment=serializer.validated_data["comment"],
                rejection_reason=serializer.validated_data[
                    "rejection_reason"
                ],
                resolution_note=serializer.validated_data[
                    "resolution_note"
                ],
            )
        except ValueError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            ReportSerializer(updated).data,
        )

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
        user = request.user

        serializer = AssignReportSerializer(
            data=request.data,
        )

        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        department = UNSET
        assignee = UNSET

        if "department" in data:
            department_id = data["department"]

            if department_id is None:
                department = None
            else:
                department = Department.objects.filter(
                    pk=department_id,
                ).select_related(
                    "organization",
                ).first()

                if department is None:
                    return Response(
                        {"error": "Department not found."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if (
                    not department.is_active
                    or not department.organization.is_active
                ):
                    return Response(
                        {"error": "Department is inactive."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        if "assignee" in data:
            assignee_id = data["assignee"]

            if assignee_id is None:
                assignee = None
            else:
                assignee = User.objects.filter(
                    pk=assignee_id,
                ).first()

                if assignee is None:
                    return Response(
                        {"error": "Assignee user not found."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

        effective_department = (
            department
            if department is not UNSET
            else report.department
        )

        if user.role == "STAFF":
            if department is None and department is not UNSET:
                raise PermissionDenied(
                    "Staff members cannot remove a report from its department."
                )

            if effective_department is not None and not user.memberships.filter(
                department=effective_department,
            ).exists():
                raise PermissionDenied(
                    "You can only assign reports to your departments."
                )

        effective_assignee = (
            assignee
            if assignee is not UNSET
            else report.assignee
        )

        if effective_assignee is not None:
            if effective_department is None:
                return Response(
                    {
                        "error": (
                            "An assignee requires a selected department."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if not effective_assignee.memberships.filter(
                department=effective_department,
            ).exists():
                return Response(
                    {
                        "error": (
                            "Assignee must belong to the selected department."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

        try:
            updated = assign_report(
                report=report,
                actor=user,
                department=department,
                assignee=assignee,
                note=data.get("note", ""),
            )
        except ValueError as exc:
            return Response(
                {"error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            ReportSerializer(updated).data,
        )


class AssignmentHistoryListView(generics.ListAPIView):
    serializer_class = AssignmentHistorySerializer
    permission_classes = [IsStaffOrAdmin]

    filter_backends = [
        DjangoFilterBackend,
        OrderingFilter,
    ]

    filterset_fields = [
        "report",
        "department",
        "assignee",
    ]

    ordering_fields = [
        "created_at",
    ]

    ordering = ["-created_at"]

    def get_queryset(self):
        user = self.request.user

        queryset = AssignmentHistory.objects.select_related(
            "report",
            "department",
            "assignee",
            "assigned_by",
        )

        if (
            user.role == "ADMIN"
            or user.is_superuser
        ):
            return queryset.all()

        department_ids = list(
            user.memberships.values_list(
                "department_id",
                flat=True,
            )
        )

        is_department_head = user.memberships.filter(
            is_head=True,
        ).exists()

        visibility = (
            Q(report__department_id__in=department_ids)
            | Q(report__assignee=user)
        )

        if is_department_head:
            visibility |= Q(report__department__isnull=True)

        return queryset.filter(visibility).distinct()
