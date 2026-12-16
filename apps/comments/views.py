from django.db import transaction
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from apps.analytics.services import log_audit_event
from apps.comments.models import Comment
from apps.comments.serializers import CommentSerializer
from apps.notifications.services import create_notification
from common.permissions import IsVerifiedResidentOrStaff
from common.services.report_access import (
    can_access_report,
    get_visible_reports_queryset,
    is_admin_user,
)


class CommentViewSet(viewsets.ModelViewSet):
    queryset = Comment.objects.none()
    serializer_class = CommentSerializer
    permission_classes = [IsVerifiedResidentOrStaff]
    filterset_fields = ["report", "is_internal"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Comment.objects.none()

        user = self.request.user

        reports = get_visible_reports_queryset(user)

        queryset = Comment.objects.select_related(
            "report",
            "author",
        ).filter(
            report__in=reports,
        )

        if user.role == "RESIDENT":
            queryset = queryset.filter(is_internal=False)

        return queryset

    def _check_comment_ownership(self, comment):
        user = self.request.user

        if is_admin_user(user):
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

        if not can_access_report(user, report):
            raise PermissionDenied(
                "You cannot comment on this report."
            )

        if user.role == "RESIDENT" and is_internal:
            raise PermissionDenied(
                "Residents cannot create internal comments."
            )

        with transaction.atomic():
            comment = serializer.save(author=user)

            log_audit_event(
                actor=user,
                action="COMMENT_CREATED",
                target_type="Comment",
                target_id=comment.id,
                metadata={
                    "report_id": report.id,
                    "is_internal": comment.is_internal,
                },
            )

            if (
                not comment.is_internal
                and report.author_id != user.id
            ):
                create_notification(
                    recipient=report.author,
                    title=(
                        "Новый комментарий к обращению "
                        f"{report.public_number}"
                    ),
                    message=comment.body[:200],
                    report=report,
                    event_type="COMMENT_CREATED",
                )

    def perform_update(self, serializer):
        comment = serializer.instance
        self._check_comment_ownership(comment)

        previous_body = comment.body

        with transaction.atomic():
            updated_comment = serializer.save()

            log_audit_event(
                actor=self.request.user,
                action="COMMENT_UPDATED",
                target_type="Comment",
                target_id=updated_comment.id,
                metadata={
                    "report_id": updated_comment.report_id,
                    "previous_body": previous_body[:200],
                    "new_body": updated_comment.body[:200],
                },
            )

    def perform_destroy(self, instance):
        self._check_comment_ownership(instance)

        with transaction.atomic():
            log_audit_event(
                actor=self.request.user,
                action="COMMENT_DELETED",
                target_type="Comment",
                target_id=instance.id,
                metadata={
                    "report_id": instance.report_id,
                    "is_internal": instance.is_internal,
                    "body": instance.body[:200],
                },
            )

            instance.delete()
