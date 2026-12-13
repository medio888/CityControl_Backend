from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import EmailVerification, PasswordReset

User = get_user_model()


class AuthenticationAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.register_url = reverse("register")
        self.verify_url = reverse("verify-email")
        self.resend_url = reverse("resend-code")
        self.login_url = reverse("login")
        self.refresh_url = reverse("token-refresh")

        self.password_reset_url = reverse("password-reset")
        self.password_reset_verify_url = reverse("password-reset-verify")
        self.password_reset_confirm_url = reverse("password-reset-confirm")

        self.email = "resident@example.com"
        self.phone = "+996700123456"
        self.password = "StrongPassword123!"

    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_registration_creates_unverified_resident(self, mock_send_email):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.register_url,
                {
                    "email": self.email,
                    "phone_number": self.phone,
                    "full_name": "РђР·Р°РјР°С‚ РўРѕРєС‚РѕРіСѓР»РѕРІ",
                    "password": self.password,
                },
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        user = User.objects.get(email=self.email)
        self.assertEqual(user.role, "RESIDENT")
        self.assertFalse(user.is_email_verified)
        self.assertTrue(EmailVerification.objects.filter(user=user).exists())
        mock_send_email.assert_called_once()

    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_duplicate_registration_is_rejected(self, mock_send_email):
        self.client.post(
            self.register_url,
            {"email": self.email, "password": self.password},
            format="json",
        )
        response = self.client.post(
            self.register_url,
            {"email": self.email, "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(User.objects.filter(email=self.email).count(), 1)

    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_email_verification(self, mock_send_email):
        self.client.post(
            self.register_url,
            {"email": self.email, "password": self.password},
            format="json",
        )

        with patch(
            "apps.accounts.services.email_verification.check_password",
            return_value=True,
        ):
            response = self.client.post(
                self.verify_url,
                {"email": self.email, "code": "123456"},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        user = User.objects.get(email=self.email)
        self.assertTrue(user.is_email_verified)

    def test_login_is_rejected_before_email_verification(self):
        User.objects.create_user(
            email=self.email,
            password=self.password,
            role="RESIDENT",
        )
        response = self.client.post(
            self.login_url,
            {"identifier": self.email, "password": self.password},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertNotIn("access", response.data)

    def test_login_with_email_and_phone_after_verification(self):
        user = User.objects.create_user(
            email=self.email,
            phone_number=self.phone,
            password=self.password,
            role="RESIDENT",
            is_email_verified=True,
        )

        res_email = self.client.post(
            self.login_url,
            {"identifier": "RESIDENT@EXAMPLE.COM", "password": self.password},
            format="json",
        )
        self.assertEqual(res_email.status_code, status.HTTP_200_OK)
        self.assertIn("access", res_email.data)
        self.assertEqual(res_email.data["user"]["id"], user.id)

        res_phone = self.client.post(
            self.login_url,
            {"identifier": self.phone, "password": self.password},
            format="json",
        )
        self.assertEqual(res_phone.status_code, status.HTTP_200_OK)
        self.assertIn("access", res_phone.data)

    def test_refresh_returns_new_access_token(self):
        user = User.objects.create_user(
            email=self.email,
            password=self.password,
            role="RESIDENT",
            is_email_verified=True,
        )
        refresh = RefreshToken.for_user(user)
        response = self.client.post(
            self.refresh_url,
            {"refresh": str(refresh)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_password_reset_request(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        User.objects.create_user(
            email=self.email,
            password=self.password,
            is_email_verified=True,
        )

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.password_reset_url,
                {"email": self.email},
                format="json",
            )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(
            PasswordReset.objects.filter(user__email=self.email).exists()
        )
        mock_send_email.assert_called_once_with(self.email, "123456")

    def test_password_reset_request_does_not_reveal_unknown_email(self):
        response = self.client.post(
            self.password_reset_url,
            {"email": "unknown@example.com"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("message", response.data)

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_password_reset_code_verification(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        user = User.objects.create_user(
            email=self.email,
            password=self.password,
            is_email_verified=True,
        )

        with self.captureOnCommitCallbacks(execute=True):
            send_response = self.client.post(
                self.password_reset_url,
                {"email": self.email},
                format="json",
            )

        self.assertEqual(send_response.status_code, status.HTTP_200_OK)

        response = self.client.post(
            self.password_reset_verify_url,
            {"email": self.email, "code": "123456"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("reset_token", response.data)
        self.assertTrue(response.data["reset_token"])

        self.assertIsNotNone(
            PasswordReset.objects.get(user=user).verified_at
        )

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_password_reset_confirm_changes_password(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        user = User.objects.create_user(
            email=self.email,
            password=self.password,
            is_email_verified=True,
        )

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                self.password_reset_url,
                {"email": self.email},
                format="json",
            )

        verify_response = self.client.post(
            self.password_reset_verify_url,
            {"email": self.email, "code": "123456"},
            format="json",
        )
        self.assertEqual(verify_response.status_code, status.HTTP_200_OK)
        self.assertIn("reset_token", verify_response.data)

        reset_token = verify_response.data["reset_token"]

        response = self.client.post(
            self.password_reset_confirm_url,
            {
                "email": self.email,
                "reset_token": reset_token,
                "new_password": "NewStrongPassword456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        user.refresh_from_db()
        self.assertTrue(user.check_password("NewStrongPassword456!"))
        self.assertIsNotNone(
            PasswordReset.objects.get(user=user).used_at
        )

        repeated_response = self.client.post(
            self.password_reset_confirm_url,
            {
                "email": self.email,
                "reset_token": reset_token,
                "new_password": "AnotherStrongPassword789!",
            },
            format="json",
        )

        self.assertEqual(
            repeated_response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_password_reset_rejects_invalid_code(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        User.objects.create_user(
            email=self.email,
            password=self.password,
            is_email_verified=True,
        )

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(
                self.password_reset_url,
                {"email": self.email},
                format="json",
            )

        response = self.client.post(
            self.password_reset_verify_url,
            {"email": self.email, "code": "000000"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_reset_confirm_without_verification_is_rejected(self):
        User.objects.create_user(
            email=self.email,
            password=self.password,
            is_email_verified=True,
        )

        response = self.client.post(
            self.password_reset_confirm_url,
            {
                "email": self.email,
                "new_password": "NewStrongPassword456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_password_reset_request_throttle(self):
        from django.core.cache import cache

        cache.clear()

        for _ in range(3):
            response = self.client.post(
                self.password_reset_url,
                {"email": "unknown@example.com"},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.post(
            self.password_reset_url,
            {"email": "unknown@example.com"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )

    def test_login_throttle(self):
        from django.core.cache import cache

        cache.clear()

        for _ in range(10):
            response = self.client.post(
                self.login_url,
                {
                    "identifier": "unknown@example.com",
                    "password": "WrongPassword123!",
                },
                format="json",
            )
            self.assertNotEqual(
                response.status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

        response = self.client.post(
            self.login_url,
            {
                "identifier": "unknown@example.com",
                "password": "WrongPassword123!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )

    def test_password_reset_verify_throttle(self):
        from django.core.cache import cache

        cache.clear()

        for _ in range(10):
            response = self.client.post(
                self.password_reset_verify_url,
                {
                    "email": "unknown@example.com",
                    "code": "123456",
                },
                format="json",
            )
            self.assertNotEqual(
                response.status_code,
                status.HTTP_429_TOO_MANY_REQUESTS,
            )

        response = self.client.post(
            self.password_reset_verify_url,
            {
                "email": "unknown@example.com",
                "code": "123456",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_429_TOO_MANY_REQUESTS,
        )
