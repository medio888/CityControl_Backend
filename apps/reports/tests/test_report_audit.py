from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.analytics.models import AuditLog
from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)
from apps.reports.models import Category, ReportStatus
from apps.reports.services.workflow import (
    assign_report,
    change_report_status,
    create_report,
)

User = get_user_model()


class ReportAuditTests(TestCase):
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

        self.organization = Organization.objects.create(
            name="Test Organization",
            code="TEST",
        )

        self.department = Department.objects.create(
            organization=self.organization,
            name="Road Department",
            code="ROAD",
        )

        StaffMembership.objects.create(
            user=self.staff,
            department=self.department,
            position="Road Department Specialist",
        )

        self.category = Category.objects.create(
            name="Road Repair",
            slug="road-repair",
            default_department=self.department,
        )

    def create_test_report(self):
        return create_report(
            author=self.resident,
            validated_data={
                "category": self.category,
                "title": "Damaged road",
                "description": "There is a damaged road in Bishkek.",
                "address": "Bishkek",
                "latitude": 42.8746,
                "longitude": 74.5698,
            },
        )

    def test_report_creation_creates_audit_log(self):
        report = self.create_test_report()

        log = AuditLog.objects.get(
            action="REPORT_CREATED",
            target_type="Report",
            target_id=str(report.id),
        )

        self.assertEqual(log.actor, self.resident)
        self.assertEqual(
            log.metadata["public_number"],
            report.public_number,
        )
        self.assertEqual(
            log.metadata["category"],
            self.category.name,
        )

    def test_report_status_change_creates_audit_log(self):
        report = self.create_test_report()
        AuditLog.objects.all().delete()

        change_report_status(
            report=report,
            actor=self.resident,
            new_status=ReportStatus.UNDER_REVIEW,
            comment="Report accepted for review.",
        )

        log = AuditLog.objects.get(
            action="REPORT_STATUS_CHANGED",
            target_type="Report",
            target_id=str(report.id),
        )

        self.assertEqual(log.actor, self.resident)
        self.assertEqual(
            log.metadata,
            {
                "from": ReportStatus.NEW,
                "to": ReportStatus.UNDER_REVIEW,
            },
        )

    def test_report_assignment_creates_audit_log(self):
        report = self.create_test_report()
        AuditLog.objects.all().delete()

        assign_report(
            report=report,
            actor=self.staff,
            department=self.department,
            assignee=self.staff,
            note="Assigned to road department.",
        )

        log = AuditLog.objects.get(
            action="REPORT_ASSIGNED",
            target_type="Report",
            target_id=str(report.id),
        )

        self.assertEqual(log.actor, self.staff)
        self.assertEqual(
            log.metadata,
            {
                "old_department_id": self.department.id,
                "new_department_id": self.department.id,
                "old_assignee_id": None,
                "new_assignee_id": self.staff.id,
            },
        )

    def test_same_status_does_not_create_audit_log(self):
        report = self.create_test_report()
        AuditLog.objects.all().delete()

        change_report_status(
            report=report,
            actor=self.resident,
            new_status=ReportStatus.NEW,
        )

        self.assertFalse(
            AuditLog.objects.filter(
                action="REPORT_STATUS_CHANGED",
                target_id=str(report.id),
            ).exists()
        )
