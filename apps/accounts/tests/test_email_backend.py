from io import BytesIO
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from django.core.mail import EmailMessage
from django.test import SimpleTestCase, override_settings

from apps.accounts.email_backend import ResendEmailBackend


class ResendEmailBackendTests(SimpleTestCase):
    def setUp(self):
        self.message = EmailMessage(
            subject="Test",
            body="Test message",
            from_email="noreply@citycontrol.kg",
            to=["test@example.com"],
        )

    @override_settings(
        RESEND_API_KEY="test-api-key",
        DEFAULT_FROM_EMAIL="noreply@citycontrol.kg",
    )
    @patch("apps.accounts.email_backend.urlopen")
    def test_successful_email_send(self, mocked_urlopen):
        response = MagicMock()
        response.__enter__.return_value = response
        response.__exit__.return_value = None
        mocked_urlopen.return_value = response

        backend = ResendEmailBackend()
        result = backend.send_messages([self.message])

        self.assertEqual(result, 1)
        mocked_urlopen.assert_called_once()

    @override_settings(
        RESEND_API_KEY="",
        DEFAULT_FROM_EMAIL="noreply@citycontrol.kg",
    )
    def test_missing_api_key_raises_error(self):
        backend = ResendEmailBackend()

        with self.assertRaises(RuntimeError):
            backend.send_messages([self.message])

    @override_settings(
        RESEND_API_KEY="test-api-key",
        DEFAULT_FROM_EMAIL="noreply@citycontrol.kg",
    )
    @patch("apps.accounts.email_backend.urlopen")
    def test_provider_error_raises_safe_error(self, mocked_urlopen):
        mocked_urlopen.side_effect = HTTPError(
            url="https://api.resend.com/emails",
            code=500,
            msg="Internal Server Error",
            hdrs=None,
            fp=BytesIO(b"private provider response"),
        )

        backend = ResendEmailBackend()

        with self.assertRaises(RuntimeError) as context:
            backend.send_messages([self.message])

        self.assertNotIn(
            "private provider response",
            str(context.exception),
        )

    @override_settings(
        RESEND_API_KEY="test-api-key",
        DEFAULT_FROM_EMAIL="noreply@citycontrol.kg",
    )
    @patch("apps.accounts.email_backend.urlopen")
    def test_fail_silently_returns_zero_on_provider_error(
        self,
        mocked_urlopen,
    ):
        mocked_urlopen.side_effect = HTTPError(
            url="https://api.resend.com/emails",
            code=500,
            msg="Internal Server Error",
            hdrs=None,
            fp=BytesIO(b"provider error"),
        )

        backend = ResendEmailBackend(fail_silently=True)
        result = backend.send_messages([self.message])

        self.assertEqual(result, 0)
