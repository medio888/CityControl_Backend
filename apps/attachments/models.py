import os
import uuid

from django.conf import settings
from django.db import models

from apps.reports.models import Report


def attachment_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"reports/{instance.report_id}/{uuid.uuid4().hex}{ext}"


class Attachment(models.Model):
    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name="attachments",
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="uploaded_attachments",
    )
    file = models.FileField(upload_to=attachment_upload_path)
    original_name = models.CharField(max_length=255)
    content_type = models.CharField(max_length=100)
    size_bytes = models.PositiveBigIntegerField()
    is_internal = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "attachments_attachment"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.original_name} ({self.report.public_number})"
