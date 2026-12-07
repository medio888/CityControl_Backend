from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.analytics.services import log_audit_event
from apps.notifications.services import create_notification
from apps.reports.models import (
    AssignmentHistory,
    Report,
    ReportStatus,
    ReportStatusHistory,
)

ALLOWED_TRANSITIONS = {
    ReportStatus.NEW: {
        ReportStatus.UNDER_REVIEW,
        ReportStatus.ASSIGNED,
        ReportStatus.REJECTED,
    },
    ReportStatus.UNDER_REVIEW: {
        ReportStatus.NEEDS_INFO,
        ReportStatus.ASSIGNED,
        ReportStatus.IN_PROGRESS,
        ReportStatus.REJECTED,
    },
    ReportStatus.NEEDS_INFO: {
        ReportStatus.UNDER_REVIEW,
        ReportStatus.ASSIGNED,
        ReportStatus.REJECTED,
        ReportStatus.CLOSED,
    },
    ReportStatus.ASSIGNED: {
        ReportStatus.IN_PROGRESS,
        ReportStatus.UNDER_REVIEW,
        ReportStatus.REJECTED,
    },
    ReportStatus.IN_PROGRESS: {
        ReportStatus.RESOLVED,
        ReportStatus.NEEDS_INFO,
        ReportStatus.REJECTED,
    },
    ReportStatus.RESOLVED: {
        ReportStatus.CLOSED,
        ReportStatus.IN_PROGRESS,
    },
    ReportStatus.REJECTED: {
        ReportStatus.CLOSED,
    },
    ReportStatus.CLOSED: set(),
}


def validate_bishkek_coordinates(latitude: Decimal, longitude: Decimal) -> None:
    bounds = getattr(
        settings,
        "BISHKEK_BOUNDS",
        {"min_lat": 42.75, "max_lat": 42.98, "min_lon": 74.40, "max_lon": 74.75},
    )
    lat = float(latitude)
    lon = float(longitude)
    if not (bounds["min_lat"] <= lat <= bounds["max_lat"] and bounds["min_lon"] <= lon <= bounds["max_lon"]):
        raise ValueError("Coordinates are outside the supported city boundary (Bishkek).")


@transaction.atomic
def create_report(author, validated_data: dict) -> Report:
    validate_bishkek_coordinates(validated_data["latitude"], validated_data["longitude"])
    category = validated_data["category"]
    department = validated_data.get("department") or category.default_department
    due_at = timezone.now() + timedelta(hours=category.sla_hours)

    report = Report.objects.create(
        author=author,
        department=department,
        due_at=due_at,
        **validated_data,
    )

    ReportStatusHistory.objects.create(
        report=report,
        from_status="",
        to_status=ReportStatus.NEW,
        changed_by=author,
        comment="Обращение зарегистрировано в системе.",
    )

    log_audit_event(
        actor=author,
        action="REPORT_CREATED",
        target_type="Report",
        target_id=str(report.id),
        metadata={"public_number": report.public_number, "category": category.name},
    )
    return report


@transaction.atomic
def change_report_status(
    report: Report,
    actor,
    new_status: str,
    comment: str = "",
    rejection_reason: str = "",
    resolution_note: str = "",
) -> Report:
    old_status = report.status
    if old_status == new_status:
        return report

    allowed = ALLOWED_TRANSITIONS.get(old_status, set())
    if new_status not in allowed:
        raise ValueError(f"Transition from {old_status} to {new_status} is not allowed.")

    if new_status == ReportStatus.REJECTED and not (rejection_reason or comment).strip():
        raise ValueError("Rejection reason is required when rejecting a report.")

    now = timezone.now()
    report.status = new_status

    if new_status == ReportStatus.REJECTED:
        report.rejection_reason = (rejection_reason or comment).strip()
    elif new_status == ReportStatus.RESOLVED:
        report.resolved_at = now
        if resolution_note or comment:
            report.resolution_note = (resolution_note or comment).strip()
    elif new_status == ReportStatus.CLOSED:
        report.closed_at = now

    report.save()

    ReportStatusHistory.objects.create(
        report=report,
        from_status=old_status,
        to_status=new_status,
        changed_by=actor,
        comment=comment or rejection_reason or resolution_note,
    )

    log_audit_event(
        actor=actor,
        action="REPORT_STATUS_CHANGED",
        target_type="Report",
        target_id=str(report.id),
        metadata={"from": old_status, "to": new_status},
    )

    if report.author_id != actor.id:
        create_notification(
            recipient=report.author,
            title=f"Статус обращения {report.public_number} изменён",
            message=f"Новый статус: {report.get_status_display()}. {comment}".strip(),
            report=report,
        )

    return report


@transaction.atomic
def assign_report(
    report: Report,
    actor,
    department=None,
    assignee=None,
    note: str = "",
) -> Report:
    if department is not None:
        report.department = department
    if assignee is not None:
        if assignee.role not in ("STAFF", "ADMIN"):
            raise ValueError("Assignee must be a STAFF or ADMIN user.")
        report.assignee = assignee

    if report.status in (ReportStatus.NEW, ReportStatus.UNDER_REVIEW, ReportStatus.NEEDS_INFO):
        old_status = report.status
        report.status = ReportStatus.ASSIGNED
        ReportStatusHistory.objects.create(
            report=report,
            from_status=old_status,
            to_status=ReportStatus.ASSIGNED,
            changed_by=actor,
            comment=note or "Обращение направлено в работу.",
        )

    report.save()

    AssignmentHistory.objects.create(
        report=report,
        department=report.department,
        assignee=report.assignee,
        assigned_by=actor,
        note=note,
    )

    log_audit_event(
        actor=actor,
        action="REPORT_ASSIGNED",
        target_type="Report",
        target_id=str(report.id),
        metadata={
            "department_id": report.department_id,
            "assignee_id": report.assignee_id,
        },
    )

    if report.assignee and report.assignee_id != actor.id:
        create_notification(
            recipient=report.assignee,
            title=f"Назначено обращение {report.public_number}",
            message=f"Вам назначено обращение «{report.title}».",
            report=report,
        )

    return report
