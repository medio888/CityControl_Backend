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
    now = timezone.now()

    with transaction.atomic():
        locked_user = (
            user.__class__.objects
            .select_for_update()
            .get(pk=user.pk)
        )

        if locked_user.is_email_verified:
            raise ValueError("Email address is already verified.")

        verification = (
            EmailVerification.objects
            .select_for_update()
            .filter(user=locked_user)
            .first()
        )

        if verification:
            elapsed = (now - verification.sent_at).total_seconds()

            if elapsed < RESEND_COOLDOWN_SECONDS:
                raise ValueError(
                    "Please wait before requesting another code."
                )

        code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"

        if verification:
            verification.code_hash = make_password(code)
            verification.expires_at = now + timedelta(
                minutes=CODE_TTL_MINUTES
            )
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
                user=locked_user,
                code_hash=make_password(code),
                expires_at=now + timedelta(minutes=CODE_TTL_MINUTES),
                attempts=0,
                sent_at=now,
            )

        transaction.on_commit(
            lambda: send_verification_email(locked_user.email, code),
            robust=True,
        )

    return verification


def verify_email_code(user, code):
    error = None
    already_verified = False

    with transaction.atomic():
        locked_user = (
            user.__class__.objects
            .select_for_update()
            .get(pk=user.pk)
        )

        verification = (
            EmailVerification.objects
            .select_for_update()
            .filter(user=locked_user)
            .first()
        )

        if verification is None:
            error = "Verification code not found."

        elif verification.is_verified():
            already_verified = True

        elif verification.attempts >= MAX_ATTEMPTS:
            error = "Maximum verification attempts exceeded."

        else:
            now = timezone.now()

            if now >= verification.expires_at:
                error = "Verification code has expired."

            elif not check_password(code, verification.code_hash):
                verification.attempts += 1
                verification.save(update_fields=["attempts"])
                error = "Invalid verification code."

            else:
                verification.verified_at = now
                verification.save(update_fields=["verified_at"])

                locked_user.is_email_verified = True
                locked_user.save(update_fields=["is_email_verified"])

    if error:
        raise ValueError(error)

    if already_verified:
        return True

    user.is_email_verified = True
    return True
