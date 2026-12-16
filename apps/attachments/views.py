from django.db import transaction
from django.http import FileResponse, Http404
from rest_framework import mixins, parsers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied

from apps.analytics.services import log_audit_event
from apps.attachments.models import Attachment
from apps.attachments.serializers import AttachmentSerializer
from common.permissions import IsVerifiedResidentOrStaff
from common.services.report_access import (
    can_access_report,
    get_visible_reports_queryset,
)


class AttachmentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    queryset = Attachment.objects.none()
    serializer_class = AttachmentSerializer
    permission_classes = [IsVerifiedResidentOrStaff]
    parser_classes = [
        parsers.MultiPartParser,
        parsers.FormParser,
        parsers.JSONParser,
    ]
    filterset_fields = ["report", "is_internal"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Attachment.objects.none()

        user = self.request.user
        reports = get_visible_reports_queryset(user)

        queryset = Attachment.objects.select_related(
            "report",
            "uploaded_by",
        ).filter(
            report__in=reports,
        )

        if user.role == "RESIDENT":
            queryset = queryset.filter(is_internal=False)

        return queryset

    def perform_create(self, serializer):
        user = self.request.user
        report = serializer.validated_data["report"]
        is_internal = serializer.validated_data.get(
            "is_internal",
            False,
        )

        if not can_access_report(user, report):
            raise PermissionDenied(
                "You cannot upload files to this report."
            )

        if user.role == "RESIDENT" and is_internal:
            raise PermissionDenied(
                "Residents cannot upload internal attachments."
            )

        with transaction.atomic():
            attachment = serializer.save(uploaded_by=user)

            log_audit_event(
                actor=user,
                action="ATTACHMENT_UPLOADED",
                target_type="Attachment",
                target_id=attachment.id,
                metadata={
                    "report_id": report.id,
                    "original_name": attachment.original_name,
                    "content_type": attachment.content_type,
                    "size_bytes": attachment.size_bytes,
                    "is_internal": attachment.is_internal,
                },
            )

    @action(
        detail=True,
        methods=["get"],
        url_path="download",
    )
    def download(self, request, pk=None):
        attachment = self.get_object()

        try:
            file_handle = attachment.file.open("rb")
        except (FileNotFoundError, OSError, ValueError) as exc:
            raise Http404("Attachment file is unavailable.") from exc

        log_audit_event(
            actor=request.user,
            action="ATTACHMENT_DOWNLOADED",
            target_type="Attachment",
            target_id=attachment.id,
            metadata={
                "report_id": attachment.report_id,
                "original_name": attachment.original_name,
            },
        )

        response = FileResponse(
            file_handle,
            as_attachment=True,
            filename=attachment.original_name,
            content_type="application/octet-stream",
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"

        return response
