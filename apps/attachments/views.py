
from django.db.models import Q
from rest_framework import mixins, parsers, viewsets
from rest_framework.exceptions import PermissionDenied

from apps.attachments.models import Attachment
from apps.attachments.serializers import AttachmentSerializer
from common.permissions import IsVerifiedResidentOrStaff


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

    def _is_privileged(self, user):
        return (
            user.role == "ADMIN"
            or user.is_superuser
            or getattr(user, "is_supervisor", False)
        )

    def _staff_has_report_access(self, user, report):
        department_ids = user.memberships.values_list(
            "department_id",
            flat=True,
        )

        return (
            report.assignee_id == user.id
            or report.department_id in department_ids
        )

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Attachment.objects.none()

        user = self.request.user

        qs = Attachment.objects.select_related(
            "report",
            "uploaded_by",
        )

        if self._is_privileged(user):
            return qs

        if user.role == "STAFF":
            department_ids = user.memberships.values_list(
                "department_id",
                flat=True,
            )

            return qs.filter(
                Q(report__department_id__in=department_ids)
                | Q(report__assignee=user)
            ).distinct()

        if user.role == "RESIDENT":
            return qs.filter(
                report__author=user,
                is_internal=False,
            )

        return Attachment.objects.none()

    def perform_create(self, serializer):
        user = self.request.user
        report = serializer.validated_data["report"]
        is_internal = serializer.validated_data.get(
            "is_internal",
            False,
        )

        if self._is_privileged(user):
            pass

        elif user.role == "RESIDENT":
            if report.author_id != user.id:
                raise PermissionDenied(
                    "You can only upload files to your own reports."
                )

            if is_internal:
                raise PermissionDenied(
                    "Residents cannot upload internal attachments."
                )

        elif user.role == "STAFF":
            if not self._staff_has_report_access(user, report):
                raise PermissionDenied(
                    "You cannot upload files to this report."
                )

        else:
            raise PermissionDenied(
                "You do not have permission to upload attachments."
            )

        serializer.save(uploaded_by=user)
