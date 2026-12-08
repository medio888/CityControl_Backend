
from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from apps.comments.models import Comment
from apps.comments.serializers import CommentSerializer
from apps.notifications.services import create_notification
from common.permissions import IsVerifiedResidentOrStaff


class CommentViewSet(viewsets.ModelViewSet):
    queryset = Comment.objects.none()
    serializer_class = CommentSerializer
    permission_classes = [IsVerifiedResidentOrStaff]
    filterset_fields = ["report", "is_internal"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Comment.objects.none()

        user = self.request.user
        qs = Comment.objects.select_related("report", "author")

        if (
            user.role == "ADMIN"
            or user.is_superuser
            or getattr(user, "is_supervisor", False)
        ):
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

        return Comment.objects.none()

    def _is_privileged(self, user):
        return (
            user.role == "ADMIN"
            or user.is_superuser
            or getattr(user, "is_supervisor", False)
        )

    def _check_comment_ownership(self, comment):
        user = self.request.user

        if self._is_privileged(user):
            return

        if comment.author_id != user.id:
            raise PermissionDenied(
                "You can only modify or delete your own comments."
            )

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
                    "You can only comment on your own reports."
                )

            if is_internal:
                raise PermissionDenied(
                    "Residents cannot create internal comments."
                )

        elif user.role == "STAFF":
            department_ids = user.memberships.values_list(
                "department_id",
                flat=True,
            )

            has_department_access = (
                report.department_id in department_ids
            )
            is_assigned = report.assignee_id == user.id

            if not has_department_access and not is_assigned:
                raise PermissionDenied(
                    "You cannot comment on this report."
                )

        else:
            raise PermissionDenied(
                "You do not have permission to create comments."
            )

        comment = serializer.save(author=user)

        if not comment.is_internal and report.author_id != user.id:
            create_notification(
                recipient=report.author,
                title=(
                    "Новый комментарий к обращению "
                    f"{report.public_number}"
                ),
                message=comment.body[:200],
                report=report,
            )

    def perform_update(self, serializer):
        self._check_comment_ownership(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._check_comment_ownership(instance)
        instance.delete()
