
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import AnonymousUser
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.analytics.models import AuditLog
from apps.analytics.services import log_audit_event
from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)
from apps.reports.models import Category, Report, ReportStatus

User = get_user_model()


class AnalyticsAPITests(APITestCase):
    def setUp(self):
        self.summary_url = reverse("analytics-summary")
        self.audit_url = reverse("audit-logs")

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
            email="other-staff@example.com",
            password="TestPassword123!",
            role="STAFF",
            is_email_verified=True,
        )

        self.admin = User.objects.create_superuser(
            email="admin@example.com",
            password="TestPassword123!",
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

        self.other_department = Department.objects.create(
            organization=self.organization,
            name="Lighting Department",
            code="LIGHT",
        )

        StaffMembership.objects.create(
            user=self.staff,
            department=self.department,
        )

        StaffMembership.objects.create(
            user=self.other_staff,
            department=self.other_department,
        )

        self.category = Category.objects.create(
            name="Test Category",
            slug="test-category",
        )

        self.own_department_report = self.create_report(
            department=self.department,
            due_at=timezone.now() - timedelta(hours=2),
        )

        self.foreign_department_report = self.create_report(
            department=self.other_department,
        )

        self.assigned_report = self.create_report(
            assignee=self.staff,
        )

        self.unassigned_report = self.create_report()

    def create_report(
        self,
        department=None,
        assignee=None,
        due_at=None,
        report_status=ReportStatus.NEW,
    ):
        return Report.objects.create(
            author=self.resident,
            category=self.category,
            title="Test report",
            description="Test description",
            address="Bishkek",
            latitude=42.8746,
            longitude=74.5698,
            department=department,
            assignee=assignee,
            due_at=due_at,
            status=report_status,
        )

    @staticmethod
    def response_items(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    def test_staff_sees_only_own_department_and_assigned_reports(self):
        self.client.force_authenticate(self.staff)

        response = self.client.get(self.summary_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_reports"], 2)

    def test_staff_sees_only_own_overdue_active_reports(self):
        self.client.force_authenticate(self.staff)

        response = self.client.get(self.summary_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["overdue_active_reports"], 1)

    def test_admin_sees_all_reports(self):
        self.client.force_authenticate(self.admin)

        response = self.client.get(self.summary_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["total_reports"], 4)

    def test_resident_cannot_access_analytics_summary(self):
        self.client.force_authenticate(self.resident)

        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unauthenticated_user_cannot_access_analytics_summary(self):
        response = self.client.get(self.summary_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_admin_can_see_audit_logs(self):
        log = log_audit_event(
            actor=self.staff,
            action="REPORT_CREATED",
            target_type="Report",
            target_id="123",
            metadata={"public_number": "CC-2026-123ABC"},
        )

        self.client.force_authenticate(self.admin)

        response = self.client.get(self.audit_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], log.id)
        self.assertEqual(items[0]["action"], "REPORT_CREATED")
        self.assertEqual(items[0]["actor_email"], self.staff.email)

    def test_staff_cannot_access_audit_logs(self):
        self.client.force_authenticate(self.staff)

        response = self.client.get(self.audit_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_resident_cannot_access_audit_logs(self):
        self.client.force_authenticate(self.resident)

        response = self.client.get(self.audit_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_unauthenticated_user_cannot_access_audit_logs(self):
        response = self.client.get(self.audit_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_audit_logs_can_be_filtered_by_action(self):
        first_log = log_audit_event(
            actor=self.staff,
            action="REPORT_CREATED",
            target_type="Report",
            target_id="1",
        )

        log_audit_event(
            actor=self.staff,
            action="REPORT_ASSIGNED",
            target_type="Report",
            target_id="2",
        )

        self.client.force_authenticate(self.admin)

        response = self.client.get(
            self.audit_url,
            {"action": "REPORT_CREATED"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], first_log.id)

    def test_audit_log_service_saves_metadata(self):
        log = log_audit_event(
            actor=self.staff,
            action="REPORT_STATUS_CHANGED",
            target_type="Report",
            target_id=42,
            metadata={
                "from": "NEW",
                "to": "IN_PROGRESS",
            },
        )

        self.assertEqual(log.actor, self.staff)
        self.assertEqual(log.target_id, "42")
        self.assertEqual(
            log.metadata,
            {
                "from": "NEW",
                "to": "IN_PROGRESS",
            },
        )

    def test_audit_log_service_supports_anonymous_actor(self):
        log = log_audit_event(
            actor=AnonymousUser(),
            action="SYSTEM_EVENT",
            target_type="System",
            target_id="1",
        )

        self.assertIsNone(log.actor)
        self.assertEqual(log.metadata, {})

    def test_audit_log_endpoint_does_not_allow_creation(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.audit_url,
            {
                "action": "FAKE_EVENT",
                "target_type": "Report",
                "target_id": "999",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

        self.assertFalse(
            AuditLog.objects.filter(action="FAKE_EVENT").exists()
        )
