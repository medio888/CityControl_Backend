
import shutil
import tempfile

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.attachments.models import Attachment
from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)
from apps.reports.models import Category, Report

User = get_user_model()


class AttachmentAPITests(APITestCase):
    def setUp(self):
        self.temp_media = tempfile.mkdtemp()
        self.media_override = override_settings(
            MEDIA_ROOT=self.temp_media,
        )
        self.media_override.enable()

        self.addCleanup(self.media_override.disable)
        self.addCleanup(shutil.rmtree, self.temp_media, ignore_errors=True)

        self.attachments_url = reverse("attachment-list")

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

    def create_attachment(
        self,
        report,
        uploaded_by,
        is_internal=False,
    ):
        return Attachment.objects.create(
            report=report,
            uploaded_by=uploaded_by,
            file=SimpleUploadedFile(
                "test.pdf",
                b"%PDF-1.4 test document",
                content_type="application/pdf",
            ),
            original_name="test.pdf",
            content_type="application/pdf",
            size_bytes=22,
            is_internal=is_internal,
        )

    @staticmethod
    def response_items(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    def test_resident_sees_only_public_attachments_on_own_reports(self):
        own_attachment = self.create_attachment(
            self.own_report,
            self.staff,
        )

        self.create_attachment(
            self.own_report,
            self.staff,
            is_internal=True,
        )

        self.create_attachment(
            self.other_report,
            self.other_staff,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.get(self.attachments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], own_attachment.id)

    def test_resident_cannot_retrieve_foreign_attachment(self):
        attachment = self.create_attachment(
            self.other_report,
            self.other_staff,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.get(
            reverse("attachment-detail", args=[attachment.id])
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_resident_can_upload_to_own_report(self):
        self.client.force_authenticate(self.resident)

        uploaded_file = SimpleUploadedFile(
            "photo.pdf",
            b"%PDF-1.4 test document",
            content_type="application/pdf",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.own_report.id,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        attachment = Attachment.objects.get(id=response.data["id"])

        self.assertEqual(attachment.uploaded_by, self.resident)
        self.assertEqual(attachment.original_name, "photo.pdf")
        self.assertEqual(attachment.content_type, "application/pdf")

    def test_resident_cannot_upload_to_foreign_report(self):
        self.client.force_authenticate(self.resident)

        uploaded_file = SimpleUploadedFile(
            "photo.pdf",
            b"%PDF-1.4 test document",
            content_type="application/pdf",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.other_report.id,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_resident_cannot_upload_internal_attachment(self):
        self.client.force_authenticate(self.resident)

        uploaded_file = SimpleUploadedFile(
            "internal.pdf",
            b"%PDF-1.4 test document",
            content_type="application/pdf",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.own_report.id,
                "file": uploaded_file,
                "is_internal": True,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_sees_attachments_in_own_department(self):
        attachment = self.create_attachment(
            self.own_report,
            self.resident,
        )

        self.create_attachment(
            self.other_report,
            self.other_resident,
        )

        self.client.force_authenticate(self.staff)

        response = self.client.get(self.attachments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        attachment_ids = {item["id"] for item in items}

        self.assertIn(attachment.id, attachment_ids)
        self.assertEqual(len(items), 1)

    def test_staff_sees_attachments_assigned_to_them(self):
        attachment = self.create_attachment(
            self.assigned_report,
            self.other_resident,
        )

        self.client.force_authenticate(self.staff)

        response = self.client.get(self.attachments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        attachment_ids = {item["id"] for item in items}

        self.assertIn(attachment.id, attachment_ids)

    def test_staff_does_not_see_unassigned_foreign_attachments(self):
        self.create_attachment(
            self.unassigned_report,
            self.other_resident,
        )

        self.client.force_authenticate(self.staff)

        response = self.client.get(self.attachments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.response_items(response)), 0)

    def test_staff_cannot_upload_to_unrelated_report(self):
        self.client.force_authenticate(self.staff)

        uploaded_file = SimpleUploadedFile(
            "file.pdf",
            b"%PDF-1.4 test document",
            content_type="application/pdf",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.other_report.id,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_can_upload_internal_attachment_to_own_department(self):
        self.client.force_authenticate(self.staff)

        uploaded_file = SimpleUploadedFile(
            "internal.pdf",
            b"%PDF-1.4 test document",
            content_type="application/pdf",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.own_report.id,
                "file": uploaded_file,
                "is_internal": True,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        attachment = Attachment.objects.get(id=response.data["id"])
        self.assertTrue(attachment.is_internal)

    def test_admin_can_see_all_attachments(self):
        own_attachment = self.create_attachment(
            self.own_report,
            self.resident,
        )

        foreign_attachment = self.create_attachment(
            self.other_report,
            self.other_resident,
            is_internal=True,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.get(self.attachments_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        attachment_ids = {item["id"] for item in items}

        self.assertIn(own_attachment.id, attachment_ids)
        self.assertIn(foreign_attachment.id, attachment_ids)

    def test_unsupported_file_extension_is_rejected(self):
        self.client.force_authenticate(self.resident)

        uploaded_file = SimpleUploadedFile(
            "document.exe",
            b"test content",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.own_report.id,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @override_settings(MAX_ATTACHMENT_SIZE_BYTES=10)
    def test_file_larger_than_limit_is_rejected(self):
        self.client.force_authenticate(self.resident)

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            b"%PDF-1.4 this file is too large",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.own_report.id,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invalid_pdf_content_is_rejected(self):
        self.client.force_authenticate(self.resident)

        uploaded_file = SimpleUploadedFile(
            "document.pdf",
            b"This is not a PDF",
        )

        response = self.client.post(
            self.attachments_url,
            {
                "report": self.own_report.id,
                "file": uploaded_file,
            },
            format="multipart",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_attachment_cannot_be_updated_or_deleted_through_api(self):
        attachment = self.create_attachment(
            self.own_report,
            self.resident,
        )

        self.client.force_authenticate(self.resident)

        detail_url = reverse(
            "attachment-detail",
            args=[attachment.id],
        )

        update_response = self.client.patch(
            detail_url,
            {"is_internal": True},
            format="json",
        )

        delete_response = self.client.delete(detail_url)

        self.assertEqual(
            update_response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )
        self.assertEqual(
            delete_response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

        self.assertTrue(
            Attachment.objects.filter(id=attachment.id).exists()
        )

    def test_unauthenticated_user_cannot_access_attachments(self):
        response = self.client.get(self.attachments_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
