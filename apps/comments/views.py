from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from apps.comments.models import Comment
from apps.comments.serializers import CommentSerializer
from apps.notifications.services import create_notification
from common.permissions import IsVerifiedResidentOrStaff


class CommentViewSet(viewsets.ModelViewSet):
    serializer_class = CommentSerializer
    permission_classes = [IsVerifiedResidentOrStaff]
    filterset_fields = ["report", "is_internal"]

    def get_queryset(self):
        user = self.request.user
        qs = Comment.objects.select_related("report", "author")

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

        if user.role == "RESIDENT":
            if report.author_id != user.id:
                raise PermissionDenied("You can only comment on your own reports.")
            if is_internal:
                raise PermissionDenied("Residents cannot create internal comments.")

        comment = serializer.save(author=user)

        if not comment.is_internal and report.author_id != user.id:
            create_notification(
                recipient=report.author,
                title=f"Новый комментарий к обращению {report.public_number}",
                message=comment.body[:200],
                report=report,
            )
