from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.hashers import check_password
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import EmailVerification, User
from apps.accounts.services.email_verification import (
    send_verification_code,
    verify_email_code,
)


class EmailVerificationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="resident@example.com",
            password="TestPassword123!",
        )

    @patch(
        "apps.accounts.services.email_verification.secrets.randbelow",
        return_value=123456,
    )
    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_send_verification_code(self, mock_send_email, mock_randbelow):
        with self.captureOnCommitCallbacks(execute=True):
            send_verification_code(self.user)

        verification = EmailVerification.objects.get(user=self.user)
        self.assertTrue(check_password("123456", verification.code_hash))
        self.assertNotEqual(verification.code_hash, "123456")
        mock_send_email.assert_called_once_with(self.user.email, "123456")

    @patch(
        "apps.accounts.services.email_verification.secrets.randbelow",
        return_value=123456,
    )
    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_successful_verification(self, mock_send_email, mock_randbelow):
        with self.captureOnCommitCallbacks(execute=True):
            send_verification_code(self.user)

        result = verify_email_code(self.user, "123456")
        self.user.refresh_from_db()
        verification = EmailVerification.objects.get(user=self.user)

        self.assertTrue(result)
        self.assertTrue(self.user.is_email_verified)
        self.assertTrue(verification.is_verified())

    @patch(
        "apps.accounts.services.email_verification.secrets.randbelow",
        return_value=123456,
    )
    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_invalid_code_increments_attempts(self, mock_send_email, mock_randbelow):
        with self.captureOnCommitCallbacks(execute=True):
            send_verification_code(self.user)

        with self.assertRaisesMessage(ValueError, "Invalid verification code."):
            verify_email_code(self.user, "000000")

        verification = EmailVerification.objects.get(user=self.user)
        self.assertEqual(verification.attempts, 1)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_email_verified)

    @patch(
        "apps.accounts.services.email_verification.secrets.randbelow",
        return_value=123456,
    )
    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_maximum_attempts(self, mock_send_email, mock_randbelow):
        with self.captureOnCommitCallbacks(execute=True):
            send_verification_code(self.user)

        for _ in range(5):
            with self.assertRaises(ValueError):
                verify_email_code(self.user, "000000")

        with self.assertRaisesMessage(ValueError, "Maximum verification attempts exceeded."):
            verify_email_code(self.user, "000000")

    @patch(
        "apps.accounts.services.email_verification.secrets.randbelow",
        return_value=123456,
    )
    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_expired_code(self, mock_send_email, mock_randbelow):
        with self.captureOnCommitCallbacks(execute=True):
            send_verification_code(self.user)

        verification = EmailVerification.objects.get(user=self.user)
        verification.expires_at = timezone.now() - timedelta(minutes=1)
        verification.save(update_fields=["expires_at"])

        with self.assertRaisesMessage(ValueError, "Verification code has expired."):
            verify_email_code(self.user, "123456")

    @patch(
        "apps.accounts.services.email_verification.secrets.randbelow",
        return_value=123456,
    )
    @patch("apps.accounts.services.email_verification.send_verification_email")
    def test_resend_cooldown(self, mock_send_email, mock_randbelow):
        with self.captureOnCommitCallbacks(execute=True):
            send_verification_code(self.user)

        with self.assertRaisesMessage(ValueError, "Please wait before requesting another code."):
            send_verification_code(self.user)
