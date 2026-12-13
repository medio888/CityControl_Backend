import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend

logger = logging.getLogger(__name__)


class ResendEmailBackend(BaseEmailBackend):
    API_URL = "https://api.resend.com/emails"

    def _handle_error(self, error):
        if self.fail_silently:
            logger.warning(
                "Resend email delivery failed: %s",
                error.__class__.__name__,
            )
            return

        raise RuntimeError(
            "Email delivery failed. Please try again later."
        ) from error

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        api_key = settings.RESEND_API_KEY

        if not api_key:
            self._handle_error(
                RuntimeError("RESEND_API_KEY is not configured.")
            )
            return 0

        sent_count = 0

        for message in email_messages:
            recipients = message.to or []

            if not recipients:
                continue

            payload = {
                "from": message.from_email or settings.DEFAULT_FROM_EMAIL,
                "to": recipients,
                "subject": message.subject,
            }

            if message.content_subtype == "html":
                payload["html"] = message.body
            else:
                payload["text"] = message.body

            if message.cc:
                payload["cc"] = message.cc

            if message.bcc:
                payload["bcc"] = message.bcc

            if message.reply_to:
                payload["reply_to"] = message.reply_to

            request = Request(
                self.API_URL,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "CityControl/1.0",
                },
                method="POST",
            )

            try:
                with urlopen(request, timeout=15) as response:
                    response.read()
                    sent_count += 1

            except HTTPError as error:
                self._handle_error(error)

            except (URLError, TimeoutError, OSError) as error:
                self._handle_error(error)

        return sent_count
