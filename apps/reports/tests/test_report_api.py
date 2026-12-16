from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)
from apps.reports.models import (
    AssignmentHistory,
    Category,
    Report,
    ReportStatus,
)

User = get_user_model()


class ReportAPITests(APITestCase):
    def setUp(self):
        self.resident = User.objects.create_user(
            email="resident@example.com",
            password="TestPassword123!",
            role="RESIDENT",
            is_email_verified=True,
        )

        self.other_resident = User.objects.create_user(
            email="other@example.com",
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

        self.regular_staff = User.objects.create_user(
            email="regular@example.com",
            password="TestPassword123!",
            role="STAFF",
            is_email_verified=True,
        )

        self.other_staff = User.objects.create_user(
            email="other.staff@example.com",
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
            position="Department Head",
            is_head=True,
        )

        StaffMembership.objects.create(
            user=self.regular_staff,
            department=self.department,
            position="Specialist",
            is_head=False,
        )

        StaffMembership.objects.create(
            user=self.other_staff,
            department=self.other_department,
            position="Specialist",
            is_head=False,
        )

        self.category = Category.objects.create(
            name="Road Repair",
            slug="road-repair",
            default_department=self.department,
        )

        self.other_category = Category.objects.create(
            name="Water Supply",
            slug="water-supply",
            default_department=self.other_department,
        )

    def create_report(
        self,
        author=None,
        category=None,
        department=None,
        assignee=None,
        report_status=ReportStatus.NEW,
        title="Test report",
    ):
        if category is None:
            category = self.category

        if department is None:
            department = category.default_department

        return Report.objects.create(
            author=author or self.resident,
            category=category,
            title=title,
            description="Test report description.",
            address="Bishkek",
            latitude=42.8746,
            longitude=74.5698,
            department=department,
            assignee=assignee,
            status=report_status,
        )

    def report_detail_url(self, report):
        return reverse(
            "report-detail",
            kwargs={"pk": report.pk},
        )

    def test_resident_sees_only_own_reports(self):
        own_report = self.create_report(
            author=self.resident,
        )

        self.create_report(
            author=self.other_resident,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.get(
            reverse("report-list"),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"]
            for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {own_report.id},
        )

    def test_resident_cannot_open_another_residents_report(self):
        report = self.create_report(
            author=self.other_resident,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.get(
            self.report_detail_url(report),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_admin_sees_all_reports(self):
        first_report = self.create_report(
            author=self.resident,
        )

        second_report = self.create_report(
            author=self.other_resident,
            category=self.other_category,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.get(
            reverse("report-list"),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"]
            for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {
                first_report.id,
                second_report.id,
            },
        )

    def test_department_head_sees_unassigned_reports(self):
        unassigned_report = self.create_report()
        Report.objects.filter(
            pk=unassigned_report.pk,
        ).update(department=None)
        unassigned_report.refresh_from_db()

        self.client.force_authenticate(self.staff)

        response = self.client.get(
            reverse("report-list"),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"]
            for item in response.data
        }

        self.assertIn(
            unassigned_report.id,
            returned_ids,
        )

    def test_regular_staff_cannot_see_unassigned_reports(self):
        unassigned_report = self.create_report()
        Report.objects.filter(
            pk=unassigned_report.pk,
        ).update(department=None)
        unassigned_report.refresh_from_db()

        self.client.force_authenticate(self.regular_staff)

        response = self.client.get(
            reverse("report-list"),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"]
            for item in response.data
        }

        self.assertNotIn(
            unassigned_report.id,
            returned_ids,
        )

    def test_staff_cannot_assign_report_to_another_department(self):
        report = self.create_report()

        self.client.force_authenticate(self.staff)

        response = self.client.post(
            reverse(
                "report-assign",
                kwargs={"pk": report.pk},
            ),
            {
                "department": self.other_department.pk,
                "assignee": self.other_staff.pk,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_assignee_must_belong_to_selected_department(self):
        report = self.create_report()

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            reverse(
                "report-assign",
                kwargs={"pk": report.pk},
            ),
            {
                "department": self.department.pk,
                "assignee": self.other_staff.pk,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertIn(
            "error",
            response.data,
        )

    def test_staff_cannot_assign_resident_as_assignee(self):
        report = self.create_report()

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            reverse(
                "report-assign",
                kwargs={"pk": report.pk},
            ),
            {
                "department": self.department.pk,
                "assignee": self.resident.pk,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_report_cannot_be_deleted(self):
        report = self.create_report()

        for user in (
            self.resident,
            self.staff,
            self.admin,
        ):
            self.client.force_authenticate(user)

            response = self.client.delete(
                self.report_detail_url(report),
            )

            self.assertEqual(
                response.status_code,
                status.HTTP_405_METHOD_NOT_ALLOWED,
            )

        self.assertTrue(
            Report.objects.filter(pk=report.pk).exists(),
        )

    def test_resident_can_edit_own_report_before_work_starts(self):
        report = self.create_report(
            author=self.resident,
            report_status=ReportStatus.NEW,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.patch(
            self.report_detail_url(report),
            {
                "title": "Updated report title",
            },
            format="json",
        )


        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        report.refresh_from_db()

        self.assertEqual(
            report.title,
            "Updated report title",
        )

    def test_resident_cannot_edit_report_after_work_starts(self):
        report = self.create_report(
            author=self.resident,
            report_status=ReportStatus.IN_PROGRESS,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.patch(
            self.report_detail_url(report),
            {
                "title": "Updated report title",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_resident_can_return_needs_info_report_to_review(self):
        report = self.create_report(
            author=self.resident,
            report_status=ReportStatus.NEEDS_INFO,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.post(
            reverse(
                "report-set-status",
                kwargs={"pk": report.pk},
            ),
            {
                "status": ReportStatus.UNDER_REVIEW,
                "comment": "Information provided.",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        report.refresh_from_db()

        self.assertEqual(
            report.status,
            ReportStatus.UNDER_REVIEW,
        )

    def test_resident_cannot_make_forbidden_status_transition(self):
        report = self.create_report(
            author=self.resident,
            report_status=ReportStatus.NEW,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.post(
            reverse(
                "report-set-status",
                kwargs={"pk": report.pk},
            ),
            {
                "status": ReportStatus.CLOSED,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_assignment_history_is_scoped_for_staff(self):
        own_report = self.create_report(
            department=self.department,
        )

        other_report = self.create_report(
            category=self.other_category,
            department=self.other_department,
        )

        AssignmentHistory.objects.create(
            report=own_report,
            department=self.department,
            assignee=self.staff,
            assigned_by=self.admin,
            note="Own department assignment.",
        )

        AssignmentHistory.objects.create(
            report=other_report,
            department=self.other_department,
            assignee=self.other_staff,
            assigned_by=self.admin,
            note="Other department assignment.",
        )

        self.client.force_authenticate(self.regular_staff)

        response = self.client.get(
            reverse("assignment-list"),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_report_ids = {
            item["report"]
            for item in response.data
        }

        self.assertEqual(
            returned_report_ids,
            {own_report.id},
        )
