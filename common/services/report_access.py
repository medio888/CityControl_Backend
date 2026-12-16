from django.db.models import Q

from apps.organizations.models import StaffMembership
from apps.reports.models import Report


def is_admin_user(user):
    if not user or not user.is_authenticated:
        return False

    return bool(
        user.is_superuser
        or user.role == "ADMIN"
    )


def get_user_department_ids(user):
    if not user or not user.is_authenticated:
        return []

    return list(
        StaffMembership.objects.filter(
            user=user,
            department__is_active=True,
        ).values_list(
            "department_id",
            flat=True,
        )
    )


def is_department_head(user):
    if not user or not user.is_authenticated:
        return False

    return StaffMembership.objects.filter(
        user=user,
        is_head=True,
        department__is_active=True,
    ).exists()


def can_access_report(user, report):
    if not user or not user.is_authenticated:
        return False

    if is_admin_user(user):
        return True

    if user.role == "RESIDENT":
        return report.author_id == user.id

    if user.role != "STAFF":
        return False

    department_ids = get_user_department_ids(user)

    if report.assignee_id == user.id:
        return True

    if report.department_id in department_ids:
        return True

    return bool(
        report.department_id is None
        and is_department_head(user)
    )


def get_visible_reports_queryset(user, queryset=None):
    if queryset is None:
        queryset = Report.objects.all()

    if not user or not user.is_authenticated:
        return queryset.none()

    if is_admin_user(user):
        return queryset

    if user.role == "RESIDENT":
        return queryset.filter(author=user)

    if user.role != "STAFF":
        return queryset.none()

    department_ids = get_user_department_ids(user)

    visibility_filter = Q(assignee=user)

    if department_ids:
        visibility_filter |= Q(
            department_id__in=department_ids,
        )

    if is_department_head(user):
        visibility_filter |= Q(department__isnull=True)

    return queryset.filter(
        visibility_filter,
    ).distinct()
