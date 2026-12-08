from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.notifications.models import Notification

User = get_user_model()


class NotificationAPITests(APITestCase):
    def setUp(self):
        self.notifications_url = reverse("notification-list")

        self.user = User.objects.create_user(
            email="resident@example.com",
            password="TestPassword123!",
            role="RESIDENT",
            is_email_verified=True,
        )
        self.other_user = User.objects.create_user(
            email="other@example.com",
            password="TestPassword123!",
            role="RESIDENT",
            is_email_verified=True,
        )

        self.notification = self.create_notification(
            recipient=self.user,
            title="Новое обращение",
            message="Ваше обращение принято.",
        )
        self.read_notification = self.create_notification(
            recipient=self.user,
            title="Обновление",
            message="Ваше обращение обновлено.",
            is_read=True,
        )
        self.other_notification = self.create_notification(
            recipient=self.other_user,
            title="Чужое уведомление",
            message="Это уведомление другого пользователя.",
        )

    @staticmethod
    def create_notification(
        recipient,
        title="Test title",
        message="Test message",
        is_read=False,
    ):
        return Notification.objects.create(
            recipient=recipient,
            title=title,
            message=message,
            is_read=is_read,
        )

    @staticmethod
    def response_items(response):
        if isinstance(response.data, dict) and "results" in response.data:
            return response.data["results"]
        return response.data

    def test_user_sees_only_own_notifications(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(self.notifications_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        items = self.response_items(response)
        notification_ids = {item["id"] for item in items}

        self.assertEqual(len(items), 2)
        self.assertIn(self.notification.id, notification_ids)
        self.assertIn(self.read_notification.id, notification_ids)
        self.assertNotIn(self.other_notification.id, notification_ids)

    def test_user_can_retrieve_own_notification(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse(
                "notification-detail",
                args=[self.notification.id],
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["id"], self.notification.id)

    def test_user_cannot_retrieve_another_users_notification(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.get(
            reverse(
                "notification-detail",
                args=[self.other_notification.id],
            )
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_can_mark_own_notification_as_read(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse(
                "notification-mark-read",
                args=[self.notification.id],
            )
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_read)

    def test_user_cannot_mark_another_users_notification_as_read(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse(
                "notification-mark-read",
                args=[self.other_notification.id],
            )
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.other_notification.refresh_from_db()
        self.assertFalse(self.other_notification.is_read)

    def test_user_can_mark_all_own_notifications_as_read(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("notification-mark-all-read")
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["marked_read"], 1)

        self.notification.refresh_from_db()
        self.read_notification.refresh_from_db()
        self.other_notification.refresh_from_db()

        self.assertTrue(self.notification.is_read)
        self.assertTrue(self.read_notification.is_read)
        self.assertFalse(self.other_notification.is_read)

    def test_unauthenticated_user_cannot_access_notifications(self):
        response = self.client.get(self.notifications_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )
