from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.analytics.services import log_audit_event
from apps.notifications.services import create_notification
from apps.reports.models import (
    AssignmentHistory,
    Report,
    ReportStatus,
    ReportStatusHistory,
)

UNSET = object()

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


def validate_bishkek_coordinates(
    latitude: Decimal,
    longitude: Decimal,
) -> None:
    bounds = getattr(
        settings,
        "BISHKEK_BOUNDS",
        {
            "min_lat": 42.75,
            "max_lat": 42.98,
            "min_lon": 74.40,
            "max_lon": 74.75,
        },
    )

    lat = float(latitude)
    lon = float(longitude)

    if not (
        bounds["min_lat"] <= lat <= bounds["max_lat"]
        and bounds["min_lon"] <= lon <= bounds["max_lon"]
    ):
        raise ValueError(
            "Coordinates are outside the supported city boundary (Bishkek)."
        )


@transaction.atomic
def create_report(author, validated_data: dict) -> Report:
    data = validated_data.copy()

    validate_bishkek_coordinates(
        data["latitude"],
        data["longitude"],
    )

    category = data["category"]

    if not category.is_active:
        raise ValueError("This category is inactive.")

    department = category.default_department

    if department is not None and (
        not department.is_active
        or not department.organization.is_active
    ):
        department = None

    due_at = timezone.now() + timedelta(hours=category.sla_hours)

    report = Report.objects.create(
        author=author,
        department=department,
        due_at=due_at,
        **data,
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
        metadata={
            "public_number": report.public_number,
            "category": category.name,
        },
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
    report = Report.objects.select_for_update().get(pk=report.pk)

    old_status = report.status

    if old_status == new_status:
        return report

    allowed = ALLOWED_TRANSITIONS.get(old_status, set())

    if new_status not in allowed:
        raise ValueError(
            f"Transition from {old_status} to {new_status} is not allowed."
        )

    if (
        new_status == ReportStatus.REJECTED
        and not (rejection_reason or comment).strip()
    ):
        raise ValueError(
            "Rejection reason is required when rejecting a report."
        )

    now = timezone.now()
    report.status = new_status

    if new_status == ReportStatus.REJECTED:
        report.rejection_reason = (
            rejection_reason or comment
        ).strip()

    elif new_status == ReportStatus.RESOLVED:
        report.resolved_at = now
        report.closed_at = None

        if resolution_note or comment:
            report.resolution_note = (
                resolution_note or comment
            ).strip()

    elif new_status == ReportStatus.CLOSED:
        report.closed_at = now

    elif new_status == ReportStatus.IN_PROGRESS:
        report.resolved_at = None
        report.closed_at = None
        report.resolution_note = ""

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
        metadata={
            "from": old_status,
            "to": new_status,
        },
    )

    if report.author_id != actor.id:
        create_notification(
            recipient=report.author,
            title=f"Статус обращения {report.public_number} изменён",
            message=(
                f"Новый статус: {report.get_status_display()}. "
                f"{comment}"
            ).strip(),
            report=report,
        )

    return report


@transaction.atomic
def assign_report(
    report: Report,
    actor,
    department=UNSET,
    assignee=UNSET,
    note: str = "",
) -> Report:
    report = Report.objects.select_for_update().get(pk=report.pk)

    old_department_id = report.department_id
    old_assignee_id = report.assignee_id
    old_status = report.status

    effective_department = (
        department
        if department is not UNSET
        else report.department
    )

    effective_assignee = (
        assignee
        if assignee is not UNSET
        else report.assignee
    )

    is_admin = (
        actor.role == "ADMIN"
        or actor.is_superuser
    )

    if not is_admin:
        if actor.role != "STAFF":
            raise PermissionDenied(
                "Only staff members and administrators can assign reports."
            )

        if department is None and department is not UNSET:
            raise PermissionDenied(
                "Staff members cannot remove a report from its department."
            )

        if effective_department is None:
            raise PermissionDenied(
                "Staff members can only assign reports to their departments."
            )

        if not actor.memberships.filter(
            department=effective_department,
        ).exists():
            raise PermissionDenied(
                "You can only assign reports to your departments."
            )

    if effective_assignee is not None:
        if effective_department is None:
            raise ValueError(
                "An assignee cannot be selected without a department."
            )

        if effective_assignee.role not in ("STAFF", "ADMIN"):
            raise ValueError(
                "Assignee must be a STAFF or ADMIN user."
            )

        is_member = effective_assignee.memberships.filter(
            department=effective_department,
        ).exists()

        if not is_member:
            raise ValueError(
                "Assignee must belong to the selected department."
            )

    if effective_department is not None and (
        not effective_department.is_active
        or not effective_department.organization.is_active
    ):
        raise ValueError(
            "Cannot assign a report to an inactive department."
        )

    new_department_id = (
        effective_department.pk
        if effective_department is not None
        else None
    )
    new_assignee_id = (
        effective_assignee.pk
        if effective_assignee is not None
        else None
    )

    if (
        old_department_id == new_department_id
        and old_assignee_id == new_assignee_id
    ):
        return report

    report.department = effective_department
    report.assignee = effective_assignee

    if (
        report.department is None
        and report.status == ReportStatus.ASSIGNED
    ):
        report.status = ReportStatus.UNDER_REVIEW

    elif (
        report.department is not None
        and report.status in (
            ReportStatus.NEW,
            ReportStatus.UNDER_REVIEW,
            ReportStatus.NEEDS_INFO,
        )
    ):
        report.status = ReportStatus.ASSIGNED

    report.save()

    if report.status != old_status:
        ReportStatusHistory.objects.create(
            report=report,
            from_status=old_status,
            to_status=report.status,
            changed_by=actor,
            comment=note or "Назначение обращения обновлено.",
        )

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
            "old_department_id": old_department_id,
            "new_department_id": report.department_id,
            "old_assignee_id": old_assignee_id,
            "new_assignee_id": report.assignee_id,
        },
    )

    if report.assignee and report.assignee_id != actor.id:
        create_notification(
            recipient=report.assignee,
            title=f"Назначено обращение {report.public_number}",
            message=(
                f"Вам назначено обращение «{report.title}»."
            ),
            report=report,
        )

    if report.author_id != actor.id:
        create_notification(
            recipient=report.author,
            title=f"Обращение {report.public_number} распределено",
            message=(
                "Ваше обращение направлено в соответствующее подразделение."
            ),
            report=report,
        )

    return report
