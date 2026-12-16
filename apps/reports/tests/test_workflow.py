from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.analytics.models import AuditLog
from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)
from apps.reports.models import (
    AssignmentHistory,
    Category,
    ReportStatus,
    ReportStatusHistory,
)
from apps.reports.services.workflow import (
    assign_report,
    change_report_status,
    create_report,
)

User = get_user_model()


class ReportWorkflowTests(TestCase):
    def setUp(self):
        self.resident = User.objects.create_user(
            email="resident@example.com",
            password="TestPassword123!",
            role="RESIDENT",
            is_email_verified=True,
        )

        self.staff = User.objects.create_user(
            email="staff@example.com",
            password="TestPassword123!",
            role="STAFF",
            is_email_verified=True,
        )

        self.other_staff = User.objects.create_user(
            email="other@example.com",
            password="TestPassword123!",
            role="STAFF",
            is_email_verified=True,
        )

        self.admin = User.objects.create_user(
            email="admin@example.com",
            password="TestPassword123!",
            role="ADMIN",
            is_email_verified=True,
        )

        self.organization = Organization.objects.create(
            name="Test Organization",
            code="TEST",
        )

        self.other_organization = Organization.objects.create(
            name="Other Organization",
            code="OTHER",
        )

        self.department = Department.objects.create(
            organization=self.organization,
            name="Road Department",
            code="ROAD",
        )

        self.other_department = Department.objects.create(
            organization=self.other_organization,
            name="Water Department",
            code="WATER",
        )

        StaffMembership.objects.create(
            user=self.staff,
            department=self.department,
            position="Specialist",
        )

        StaffMembership.objects.create(
            user=self.other_staff,
            department=self.other_department,
            position="Specialist",
        )

        self.category = Category.objects.create(
            name="Road Repair",
            slug="road-repair",
            default_department=self.department,
        )

    def create_report(self, report_status=ReportStatus.NEW):
        return create_report(
            author=self.resident,
            validated_data={
                "category": self.category,
                "title": "Damaged road",
                "description": "There is a damaged road.",
                "address": "Bishkek",
                "latitude": 42.8746,
                "longitude": 74.5698,
            },
        )

    def test_resident_cannot_assign_report(self):
        report = self.create_report()

        with self.assertRaises(PermissionDenied):
            assign_report(
                report=report,
                actor=self.resident,
                department=self.department,
                assignee=self.staff,
            )

    def test_staff_cannot_assign_to_another_department(self):
        report = self.create_report()

        with self.assertRaises(PermissionDenied):
            assign_report(
                report=report,
                actor=self.staff,
                department=self.other_department,
                assignee=self.other_staff,
            )

    def test_staff_cannot_clear_department(self):
        report = self.create_report()

        with self.assertRaises(PermissionDenied):
            assign_report(
                report=report,
                actor=self.staff,
                department=None,
                assignee=None,
            )

    def test_admin_can_clear_department_and_assignee(self):
        report = self.create_report()

        assign_report(
            report=report,
            actor=self.admin,
            department=None,
            assignee=None,
        )

        report.refresh_from_db()

        self.assertIsNone(report.department)
        self.assertIsNone(report.assignee)

    def test_noop_assignment_does_not_create_history_or_audit(self):
        report = self.create_report()

        assign_report(
            report=report,
            actor=self.staff,
            department=self.department,
            assignee=self.staff,
        )

        history_count = AssignmentHistory.objects.count()
        audit_count = AuditLog.objects.filter(
            action="REPORT_ASSIGNED",
            target_type="Report",
            target_id=str(report.id),
        ).count()

        assign_report(
            report=report,
            actor=self.staff,
            department=self.department,
            assignee=self.staff,
            note="Repeated assignment.",
        )

        self.assertEqual(
            AssignmentHistory.objects.count(),
            history_count,
        )

        self.assertEqual(
            AuditLog.objects.filter(
                action="REPORT_ASSIGNED",
                target_type="Report",
                target_id=str(report.id),
            ).count(),
            audit_count,
        )

    def test_resolution_note_is_cleared_when_work_restarts(self):
        report = self.create_report()

        report.status = ReportStatus.RESOLVED
        report.resolution_note = "Completed."
        report.resolved_at = timezone.now()
        report.save()

        change_report_status(
            report=report,
            actor=self.staff,
            new_status=ReportStatus.IN_PROGRESS,
        )

        report.refresh_from_db()

        self.assertEqual(
            report.resolution_note,
            "",
        )
        self.assertIsNone(report.resolved_at)
        self.assertIsNone(report.closed_at)

    def test_rejected_before_due_date_is_not_overdue_after_closing(self):
        report = self.create_report()

        due_at = timezone.now()
        rejected_at = due_at - timedelta(hours=1)
        closed_at = due_at + timedelta(hours=5)

        report.due_at = due_at
        report.status = ReportStatus.CLOSED
        report.closed_at = closed_at
        report.save()

        history = ReportStatusHistory.objects.create(
            report=report,
            from_status=ReportStatus.NEW,
            to_status=ReportStatus.REJECTED,
            changed_by=self.staff,
            comment="Rejected.",
        )

        ReportStatusHistory.objects.filter(
            pk=history.pk,
        ).update(created_at=rejected_at)

        self.assertFalse(report.is_overdue)

    def test_rejected_after_due_date_is_overdue(self):
        report = self.create_report()

        due_at = timezone.now() - timedelta(hours=3)
        rejected_at = due_at + timedelta(hours=1)

        report.due_at = due_at
        report.status = ReportStatus.REJECTED
        report.save()

        history = ReportStatusHistory.objects.create(
            report=report,
            from_status=ReportStatus.NEW,
            to_status=ReportStatus.REJECTED,
            changed_by=self.staff,
            comment="Rejected.",
        )

        ReportStatusHistory.objects.filter(
            pk=history.pk,
        ).update(created_at=rejected_at)

        self.assertTrue(report.is_overdue)

    def test_resolved_before_due_date_is_not_overdue_after_closing(self):
        report = self.create_report()

        due_at = timezone.now()
        resolved_at = due_at - timedelta(hours=2)
        closed_at = due_at + timedelta(hours=4)

        report.due_at = due_at
        report.status = ReportStatus.CLOSED
        report.resolved_at = resolved_at
        report.closed_at = closed_at
        report.save()

        history = ReportStatusHistory.objects.create(
            report=report,
            from_status=ReportStatus.IN_PROGRESS,
            to_status=ReportStatus.RESOLVED,
            changed_by=self.staff,
        )

        ReportStatusHistory.objects.filter(
            pk=history.pk,
        ).update(created_at=resolved_at)

        self.assertFalse(report.is_overdue)
