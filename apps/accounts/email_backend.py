import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


class ResendEmailBackend(BaseEmailBackend):
    API_URL = "https://api.resend.com/emails"

    def send_messages(self, email_messages):
        if not email_messages:
            return 0

        api_key = settings.RESEND_API_KEY

        if not api_key:
            raise RuntimeError("RESEND_API_KEY is not configured.")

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
                error_body = error.read().decode(
                    "utf-8",
                    errors="replace",
                )
                raise RuntimeError(
                    f"Resend API returned HTTP {error.code}: {error_body}"
                ) from error

            except URLError as error:
                raise RuntimeError(
                    f"Could not connect to Resend API: {error.reason}"
                ) from error

        return sent_count
