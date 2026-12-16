import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.organizations.models import Department


class ReportStatus(models.TextChoices):
    NEW = "NEW", "Создано"
    UNDER_REVIEW = "UNDER_REVIEW", "На проверке"
    NEEDS_INFO = "NEEDS_INFO", "Требуется уточнение"
    ASSIGNED = "ASSIGNED", "Назначено"
    IN_PROGRESS = "IN_PROGRESS", "В работе"
    RESOLVED = "RESOLVED", "Выполнено"
    REJECTED = "REJECTED", "Отклонено"
    CLOSED = "CLOSED", "Закрыто"


class Category(models.Model):
    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(max_length=160, unique=True)
    description = models.TextField(blank=True, default="")
    default_department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="default_categories",
    )
    sla_hours = models.PositiveIntegerField(default=72)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "reports_category"
        verbose_name_plural = "Categories"
        ordering = ["name"]

    def __str__(self):
        return self.name


def generate_public_number():
    year = timezone.now().year
    token = uuid.uuid4().hex[:6].upper()
    return f"CC-{year}-{token}"


class Report(models.Model):
    public_number = models.CharField(
        max_length=24,
        unique=True,
        default=generate_public_number,
        editable=False,
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="authored_reports",
    )
    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,
        related_name="reports",
    )
    title = models.CharField(max_length=255)
    description = models.TextField()
    address = models.CharField(max_length=500, blank=True, default="")
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    status = models.CharField(
        max_length=20,
        choices=ReportStatus.choices,
        default=ReportStatus.NEW,
    )
    rejection_reason = models.TextField(blank=True, default="")
    resolution_note = models.TextField(blank=True, default="")

    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_reports",
    )

    due_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "reports_report"
        ordering = ["-created_at"]

    @property
    def is_overdue(self) -> bool:
        if not self.due_at:
            return False

        terminal_statuses = (
            ReportStatus.RESOLVED,
            ReportStatus.REJECTED,
        )

        if self.status in (
            ReportStatus.RESOLVED,
            ReportStatus.REJECTED,
            ReportStatus.CLOSED,
        ):
            completion_time = (
                self.status_history.filter(
                    to_status__in=terminal_statuses,
                )
                .order_by("created_at")
                .values_list("created_at", flat=True)
                .first()
            )

            if completion_time is None:
                completion_time = self.resolved_at or self.closed_at

            if completion_time is not None:
                return completion_time > self.due_at

        return timezone.now() > self.due_at

    def __str__(self):
        return f"{self.public_number}: {self.title}"


class ReportStatusHistory(models.Model):
    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(max_length=20, blank=True, default="")
    to_status = models.CharField(max_length=20, choices=ReportStatus.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
    )
    comment = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reports_status_history"
        ordering = ["created_at"]


class AssignmentHistory(models.Model):
    report = models.ForeignKey(
        Report,
        on_delete=models.CASCADE,
        related_name="assignments",
    )
    department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assignment_records",
    )
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="performed_assignments",
    )
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reports_assignment_history"
        ordering = ["-created_at"]
