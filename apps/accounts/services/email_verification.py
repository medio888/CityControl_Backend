import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import EmailVerification

CODE_LENGTH = 6
CODE_TTL_MINUTES = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_ATTEMPTS = 5


def send_verification_email(email, code):
    send_mail(
        subject="Подтверждение электронной почты CityControl",
        message=(
            f"Ваш код подтверждения: {code}\n\n"
            f"Код действителен {CODE_TTL_MINUTES} минут."
        ),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[email],
        fail_silently=False,
    )


def send_verification_code(user):
    if user.is_email_verified:
        raise ValueError("Email address is already verified.")

    now = timezone.now()

    verification = EmailVerification.objects.filter(user=user).first()

    if verification:
        elapsed = (now - verification.sent_at).total_seconds()

        if elapsed < RESEND_COOLDOWN_SECONDS:
            raise ValueError("Please wait before requesting another code.")

    code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"

    if verification:
        verification.code_hash = make_password(code)
        verification.expires_at = now + timedelta(minutes=CODE_TTL_MINUTES)
        verification.attempts = 0
        verification.sent_at = now
        verification.verified_at = None
        verification.save(
            update_fields=[
                "code_hash",
                "expires_at",
                "attempts",
                "sent_at",
                "verified_at",
            ]
        )
    else:
        verification = EmailVerification.objects.create(
            user=user,
            code_hash=make_password(code),
            expires_at=now + timedelta(minutes=CODE_TTL_MINUTES),
            attempts=0,
            sent_at=now,
        )

    transaction.on_commit(
        lambda: send_verification_email(user.email, code)
    )

    return verification


def verify_email_code(user, code):
    verification = EmailVerification.objects.filter(user=user).first()

    if verification is None:
        raise ValueError("Verification code not found.")

    if verification.is_verified():
        return True

    if verification.attempts >= MAX_ATTEMPTS:
        raise ValueError("Maximum verification attempts exceeded.")

    if timezone.now() >= verification.expires_at:
        raise ValueError("Verification code has expired.")

    if not check_password(code, verification.code_hash):
        verification.attempts += 1
        verification.save(update_fields=["attempts"])
        raise ValueError("Invalid verification code.")

    verification.verified_at = timezone.now()
    verification.save(update_fields=["verified_at"])

    user.is_email_verified = True
    user.save(update_fields=["is_email_verified"])

    return True
