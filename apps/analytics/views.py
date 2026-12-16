from django.db.models import Count
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics.models import AuditLog
from apps.analytics.serializers import AuditLogSerializer
from apps.reports.models import ReportStatus
from common.permissions import IsAdminRole, IsStaffOrAdmin
from common.services.report_access import get_visible_reports_queryset


class AnalyticsSummaryView(APIView):
    permission_classes = [IsStaffOrAdmin]

    @extend_schema(
        responses={
            200: inline_serializer(
                name="AnalyticsSummaryResponse",
                fields={
                    "total_reports": serializers.IntegerField(),
                    "overdue_active_reports": serializers.IntegerField(),
                    "by_status": serializers.ListField(
                        child=serializers.DictField()
                    ),
                    "by_category": serializers.ListField(
                        child=serializers.DictField()
                    ),
                    "by_department": serializers.ListField(
                        child=serializers.DictField()
                    ),
                },
            ),
        },
        tags=["Analytics"],
        summary="Get reports analytics summary",
    )
    def get(self, request):
        queryset = get_visible_reports_queryset(request.user)

        now = timezone.now()
        total = queryset.count()

        overdue_active = queryset.exclude(
            status__in=[
                ReportStatus.RESOLVED,
                ReportStatus.REJECTED,
                ReportStatus.CLOSED,
            ]
        ).filter(
            due_at__lt=now,
        ).count()

        by_status = list(
            queryset.values("status")
            .annotate(count=Count("id"))
            .order_by("status")
        )

        by_category = list(
            queryset.values("category__id", "category__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        by_department = list(
            queryset.values("department__id", "department__name")
            .annotate(count=Count("id"))
            .order_by("-count")
        )

        return Response(
            {
                "total_reports": total,
                "overdue_active_reports": overdue_active,
                "by_status": by_status,
                "by_category": by_category,
                "by_department": by_department,
            }
        )


class AuditLogListView(generics.ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminRole]
    queryset = AuditLog.objects.select_related("actor").all()
    filterset_fields = ["action", "target_type", "actor"]
