from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.hashers import check_password
from django.test import TestCase
from django.utils import timezone

from apps.accounts.models import PasswordReset, User
from apps.accounts.services.password_reset import (
    confirm_password_reset,
    send_password_reset_code,
    verify_password_reset_code,
)


class PasswordResetTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="resident@example.com",
            password="OldPassword123!",
        )
        self.user.is_email_verified = True
        self.user.save(update_fields=["is_email_verified"])

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_send_password_reset_code(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        reset = PasswordReset.objects.get(user=self.user)

        self.assertTrue(check_password("123456", reset.code_hash))
        self.assertNotEqual(reset.code_hash, "123456")
        mock_send_email.assert_called_once_with(
            self.user.email,
            "123456",
        )

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_successful_code_verification(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        result = verify_password_reset_code(self.user, "123456")

        reset = PasswordReset.objects.get(user=self.user)

        self.assertTrue(result)
        self.assertIsInstance(result, str)
        self.assertTrue(result)
        self.assertIsNotNone(reset.verified_at)
        self.assertIsNotNone(reset.reset_token_hash)
        self.assertIsNotNone(reset.reset_token_expires_at)

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_invalid_code_increments_attempts(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        with self.assertRaisesMessage(
            ValueError,
            "Invalid verification code.",
        ):
            verify_password_reset_code(self.user, "000000")

        reset = PasswordReset.objects.get(user=self.user)
        self.assertEqual(reset.attempts, 1)

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_maximum_verification_attempts(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        for _ in range(5):
            with self.assertRaises(ValueError):
                verify_password_reset_code(self.user, "000000")

        with self.assertRaisesMessage(
            ValueError,
            "Maximum verification attempts exceeded.",
        ):
            verify_password_reset_code(self.user, "000000")

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_expired_code(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        reset = PasswordReset.objects.get(user=self.user)
        reset.expires_at = timezone.now() - timedelta(minutes=1)
        reset.save(update_fields=["expires_at"])

        with self.assertRaisesMessage(
            ValueError,
            "Verification code has expired.",
        ):
            verify_password_reset_code(self.user, "123456")

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_resend_cooldown(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        with self.assertRaisesMessage(
            ValueError,
            "Please wait before requesting another code.",
        ):
            send_password_reset_code(self.user)

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_successful_password_reset(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        reset_token = verify_password_reset_code(
            self.user,
            "123456",
        )

        confirm_password_reset(
            self.user,
            reset_token,
            "NewSecurePassword456!",
        )

        self.user.refresh_from_db()
        reset = PasswordReset.objects.get(user=self.user)

        self.assertTrue(
            self.user.check_password("NewSecurePassword456!")
        )
        self.assertIsNotNone(reset.used_at)
        self.assertIsNone(reset.reset_token_hash)
        self.assertIsNone(reset.reset_token_expires_at)

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_code_cannot_be_reused_after_password_reset(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        reset_token = verify_password_reset_code(
            self.user,
            "123456",
        )

        confirm_password_reset(
            self.user,
            reset_token,
            "NewSecurePassword456!",
        )

        with self.assertRaisesMessage(
            ValueError,
            "Password reset request not found.",
        ):
            verify_password_reset_code(self.user, "123456")

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_code_cannot_be_verified_twice(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        verify_password_reset_code(self.user, "123456")

        with self.assertRaisesMessage(
            ValueError,
            "Verification code has already been verified.",
        ):
            verify_password_reset_code(self.user, "123456")

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_password_reset_confirmation_expires_after_ten_minutes(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        reset_token = verify_password_reset_code(
            self.user,
            "123456",
        )

        reset = PasswordReset.objects.get(user=self.user)
        reset.reset_token_expires_at = (
            timezone.now() - timedelta(minutes=1)
        )
        reset.save(update_fields=["reset_token_expires_at"])

        with self.assertRaisesMessage(
            ValueError,
            "Password reset token has expired.",
        ):
            confirm_password_reset(
                self.user,
                reset_token,
                "NewSecurePassword456!",
            )

        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("OldPassword123!"))

    @patch(
        "apps.accounts.services.password_reset.secrets.randbelow",
        return_value=123456,
    )
    @patch(
        "apps.accounts.services.password_reset.send_password_reset_email"
    )
    def test_resend_cooldown_after_password_reset(
        self,
        mock_send_email,
        mock_randbelow,
    ):
        with self.captureOnCommitCallbacks(execute=True):
            send_password_reset_code(self.user)

        reset_token = verify_password_reset_code(
            self.user,
            "123456",
        )

        confirm_password_reset(
            self.user,
            reset_token,
            "NewSecurePassword456!",
        )

        with self.assertRaisesMessage(
            ValueError,
            "Please wait before requesting another code.",
        ):
            send_password_reset_code(self.user)

        self.assertEqual(mock_send_email.call_count, 1)
