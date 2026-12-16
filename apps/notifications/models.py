from django.conf import settings
from django.db import models


class Notification(models.Model):
    class EventType(models.TextChoices):
        GENERAL = "GENERAL", "General"
        REPORT_CREATED = "REPORT_CREATED", "Report created"
        REPORT_STATUS_CHANGED = (
            "REPORT_STATUS_CHANGED",
            "Report status changed",
        )
        REPORT_ASSIGNED = "REPORT_ASSIGNED", "Report assigned"
        COMMENT_CREATED = "COMMENT_CREATED", "Comment created"
        ATTACHMENT_UPLOADED = (
            "ATTACHMENT_UPLOADED",
            "Attachment uploaded",
        )

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    report = models.ForeignKey(
        "reports.Report",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="notifications",
    )
    event_type = models.CharField(
        max_length=40,
        choices=EventType.choices,
        default=EventType.GENERAL,
    )
    title = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications_notification"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["recipient", "is_read"],
                name="notif_rec_read_idx",
            ),
            models.Index(
                fields=["recipient", "created_at"],
                name="notif_rec_created_idx",
            ),
        ]

    def __str__(self):
        return f"Notification to {self.recipient_id}: {self.title}"
