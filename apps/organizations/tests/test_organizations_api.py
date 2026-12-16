from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.organizations.models import (
    Department,
    Organization,
    StaffMembership,
)

User = get_user_model()


class OrganizationsAPITests(APITestCase):
    def setUp(self):
        self.organization_url = reverse("organization-list")
        self.department_url = reverse("department-list")
        self.membership_url = reverse("membership-list")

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
            name="Transport Department",
            code="TRANSPORT",
        )

        self.department = Department.objects.create(
            organization=self.organization,
            name="Road Maintenance",
            code="ROAD",
        )

        self.other_department = Department.objects.create(
            organization=self.organization,
            name="Street Lighting",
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

    @staticmethod
    def response_items(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]

        return response.data

    def test_authenticated_resident_can_view_active_organizations(self):
        self.client.force_authenticate(self.resident)

        response = self.client.get(self.organization_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["id"], self.organization.id)

    def test_resident_does_not_see_inactive_organizations(self):
        inactive = Organization.objects.create(
            name="Inactive Organization",
            code="INACTIVE",
            is_active=False,
        )

        self.client.force_authenticate(self.resident)

        response = self.client.get(self.organization_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        ids = {
            item["id"]
            for item in self.response_items(response)
        }

        self.assertNotIn(inactive.id, ids)

    def test_admin_can_view_inactive_organizations(self):
        inactive = Organization.objects.create(
            name="Inactive Organization",
            code="INACTIVE",
            is_active=False,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.get(self.organization_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        ids = {
            item["id"]
            for item in self.response_items(response)
        }

        self.assertIn(inactive.id, ids)

    def test_resident_can_view_active_departments(self):
        self.client.force_authenticate(self.resident)

        response = self.client.get(self.department_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        ids = {
            item["id"]
            for item in self.response_items(response)
        }

        self.assertIn(self.department.id, ids)

    def test_resident_does_not_see_departments_of_inactive_organizations(self):
        inactive_org = Organization.objects.create(
            name="Inactive Organization",
            code="INACTIVE",
            is_active=False,
        )

        inactive_department = Department.objects.create(
            organization=inactive_org,
            name="Inactive Department",
            code="INACTIVE-DEPT",
        )

        self.client.force_authenticate(self.resident)

        response = self.client.get(self.department_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        ids = {
            item["id"]
            for item in self.response_items(response)
        }

        self.assertNotIn(inactive_department.id, ids)

    def test_resident_cannot_view_staff_memberships(self):
        self.client.force_authenticate(self.resident)

        response = self.client.get(self.membership_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_staff_sees_only_own_memberships(self):
        self.client.force_authenticate(self.staff)

        response = self.client.get(self.membership_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)

        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["user"], self.staff.id)

    def test_staff_cannot_retrieve_another_staff_membership(self):
        other_membership = StaffMembership.objects.get(
            user=self.other_staff,
            department=self.other_department,
        )

        self.client.force_authenticate(self.staff)

        response = self.client.get(
            reverse(
                "membership-detail",
                args=[other_membership.id],
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_admin_can_view_all_memberships(self):
        self.client.force_authenticate(self.admin)

        response = self.client.get(self.membership_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(self.response_items(response)), 2)

    def test_staff_cannot_create_membership(self):
        self.client.force_authenticate(self.staff)

        response = self.client.post(
            self.membership_url,
            {
                "user": self.other_staff.id,
                "department": self.department.id,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_create_staff_membership(self):
        new_staff = User.objects.create_user(
            email="new-staff@example.com",
            password="TestPassword123!",
            role="STAFF",
            is_email_verified=True,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.membership_url,
            {
                "user": new_staff.id,
                "department": self.department.id,
                "position": "Engineer",
                "is_head": False,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            StaffMembership.objects.filter(
                user=new_staff,
                department=self.department,
            ).exists()
        )

    def test_admin_cannot_add_resident_to_department(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.membership_url,
            {
                "user": self.resident.id,
                "department": self.department.id,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertFalse(
            StaffMembership.objects.filter(
                user=self.resident,
                department=self.department,
            ).exists()
        )

    def test_admin_cannot_add_inactive_user_to_department(self):
        inactive_staff = User.objects.create_user(
            email="inactive-staff@example.com",
            password="TestPassword123!",
            role="STAFF",
            is_active=False,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.membership_url,
            {
                "user": inactive_staff.id,
                "department": self.department.id,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_admin_cannot_add_staff_to_inactive_department(self):
        inactive_department = Department.objects.create(
            organization=self.organization,
            name="Inactive Department",
            code="INACTIVE-DEPT",
            is_active=False,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.membership_url,
            {
                "user": self.other_staff.id,
                "department": inactive_department.id,
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_resident_cannot_create_organization(self):
        self.client.force_authenticate(self.resident)

        response = self.client.post(
            self.organization_url,
            {
                "name": "New Organization",
                "code": "NEW",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_create_organization(self):
        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.organization_url,
            {
                "name": "New Organization",
                "code": "NEW",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertTrue(
            Organization.objects.filter(code="NEW").exists()
        )

    def test_admin_cannot_create_department_in_inactive_organization(self):
        inactive_org = Organization.objects.create(
            name="Inactive Organization",
            code="INACTIVE",
            is_active=False,
        )

        self.client.force_authenticate(self.admin)

        response = self.client.post(
            self.department_url,
            {
                "organization": inactive_org.id,
                "name": "New Department",
                "code": "NEW-DEPT",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
