from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.comments.models import Comment
from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)
from apps.reports.models import Category, Report

User = get_user_model()


class CommentAPITests(APITestCase):
    def setUp(self):
        self.comments_url = reverse("comment-list")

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

        self.own_report = self.create_report(
            author=self.resident,
            department=self.department,
        )
        self.other_report = self.create_report(
            author=self.other_resident,
            department=self.other_department,
        )
        self.unassigned_report = self.create_report(
            author=self.other_resident,
        )
        self.assigned_report = self.create_report(
            author=self.other_resident,
            assignee=self.staff,
        )

    def create_report(self, author, department=None, assignee=None):
        return Report.objects.create(
            author=author,
            category=self.category,
            title="Test report",
            description="Test description",
            address="Bishkek",
            latitude=42.8746,
            longitude=74.5698,
            department=department,
            assignee=assignee,
        )

    def create_comment(self, report, author, body="Test comment", is_internal=False):
        return Comment.objects.create(
            report=report,
            author=author,
            body=body,
            is_internal=is_internal,
        )

    @staticmethod
    def response_items(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    def test_resident_sees_only_public_comments_on_own_reports(self):
        own_comment = self.create_comment(
            report=self.own_report,
            author=self.staff,
        )
        self.create_comment(
            report=self.own_report,
            author=self.staff,
            body="Internal note",
            is_internal=True,
        )
        self.create_comment(
            report=self.other_report,
            author=self.other_staff,
        )

        self.client.force_authenticate(self.resident)
        response = self.client.get(self.comments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], own_comment.id)

    def test_staff_sees_comments_in_own_department(self):
        department_comment = self.create_comment(
            report=self.own_report,
            author=self.resident,
        )
        self.create_comment(
            report=self.other_report,
            author=self.other_resident,
        )

        self.client.force_authenticate(self.staff)
        response = self.client.get(self.comments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        comment_ids = {item["id"] for item in items}

        self.assertIn(department_comment.id, comment_ids)

    def test_staff_does_not_see_unassigned_reports_outside_own_department(self):
        self.create_comment(
            report=self.unassigned_report,
            author=self.other_resident,
        )

        self.client.force_authenticate(self.staff)
        response = self.client.get(self.comments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.response_items(response)), 0)

    def test_staff_sees_comments_on_reports_assigned_to_them(self):
        assigned_comment = self.create_comment(
            report=self.assigned_report,
            author=self.other_resident,
        )

        self.client.force_authenticate(self.staff)
        response = self.client.get(self.comments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        comment_ids = {item["id"] for item in items}

        self.assertIn(assigned_comment.id, comment_ids)

    def test_resident_cannot_comment_on_another_users_report(self):
        self.client.force_authenticate(self.resident)

        response = self.client.post(
            self.comments_url,
            {
                "report": self.other_report.id,
                "body": "Comment on another report",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertFalse(
            Comment.objects.filter(
                report=self.other_report,
                author=self.resident,
            ).exists()
        )

    def test_resident_cannot_create_internal_comment(self):
        self.client.force_authenticate(self.resident)

        response = self.client.post(
            self.comments_url,
            {
                "report": self.own_report.id,
                "body": "Internal comment",
                "is_internal": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_cannot_comment_on_unrelated_report(self):
        self.client.force_authenticate(self.staff)

        response = self.client.post(
            self.comments_url,
            {
                "report": self.other_report.id,
                "body": "Comment from unrelated department",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_user_cannot_update_another_users_comment(self):
        comment = self.create_comment(
            report=self.own_report,
            author=self.staff,
        )

        self.client.force_authenticate(self.resident)
        response = self.client.patch(
            reverse("comment-detail", args=[comment.id]),
            {"body": "Changed comment"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        comment.refresh_from_db()
        self.assertEqual(comment.body, "Test comment")

    def test_user_cannot_delete_another_users_comment(self):
        comment = self.create_comment(
            report=self.own_report,
            author=self.staff,
        )

        self.client.force_authenticate(self.resident)
        response = self.client.delete(
            reverse("comment-detail", args=[comment.id])
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Comment.objects.filter(pk=comment.id).exists())

    def test_comment_author_can_update_own_comment(self):
        comment = self.create_comment(
            report=self.own_report,
            author=self.resident,
        )

        self.client.force_authenticate(self.resident)
        response = self.client.patch(
            reverse("comment-detail", args=[comment.id]),
            {"body": "Updated own comment"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        comment.refresh_from_db()
        self.assertEqual(comment.body, "Updated own comment")

    def test_admin_can_access_all_comments(self):
        comment = self.create_comment(
            report=self.other_report,
            author=self.other_resident,
            is_internal=True,
        )

        self.client.force_authenticate(self.admin)
        response = self.client.get(self.comments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        comment_ids = {item["id"] for item in items}

        self.assertIn(comment.id, comment_ids)
