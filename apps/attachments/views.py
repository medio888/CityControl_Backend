from django.db.models import Q
from rest_framework import parsers, viewsets
from rest_framework.exceptions import PermissionDenied

from apps.attachments.models import Attachment
from apps.attachments.serializers import AttachmentSerializer
from common.permissions import IsVerifiedResidentOrStaff


class AttachmentViewSet(viewsets.ModelViewSet):
    serializer_class = AttachmentSerializer
    permission_classes = [IsVerifiedResidentOrStaff]
    parser_classes = [parsers.MultiPartParser, parsers.FormParser]
    filterset_fields = ["report", "is_internal"]

    def get_queryset(self):
        user = self.request.user
        qs = Attachment.objects.select_related("report", "uploaded_by")

        if user.role == "ADMIN" or user.is_superuser or getattr(user, "is_supervisor", False):
            return qs

        if user.role == "STAFF":
            dept_ids = user.memberships.values_list("department_id", flat=True)
            return qs.filter(
                Q(report__department_id__in=dept_ids)
                | Q(report__assignee=user)
                | Q(report__department__isnull=True)
            ).distinct()

        return qs.filter(report__author=user, is_internal=False)

    def perform_create(self, serializer):
        user = self.request.user
        report = serializer.validated_data["report"]
        is_internal = serializer.validated_data.get("is_internal", False)
        uploaded_file = serializer.validated_data["file"]

        if user.role == "RESIDENT":
            if report.author_id != user.id:
                raise PermissionDenied("You can only upload files to your own reports.")
            if is_internal:
                raise PermissionDenied("Residents cannot upload internal attachments.")

        serializer.save(
            uploaded_by=user,
            original_name=uploaded_file.name,
            content_type=getattr(uploaded_file, "content_type", "application/octet-stream"),
            size_bytes=uploaded_file.size,
        )
