import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import PasswordReset

CODE_LENGTH = 6
CODE_TTL_MINUTES = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_ATTEMPTS = 5
RESET_TOKEN_TTL_MINUTES = 10


def send_password_reset_email(email, code):
    send_mail(
        subject="Восстановление пароля CityControl",
        message=(
            f"Ваш код восстановления пароля: {code}\n\n"
            f"Код действителен {CODE_TTL_MINUTES} минут.\n"
            "Если вы не запрашивали восстановление, "
            "просто проигнорируйте это письмо."
        ),
        from_email=None,
        recipient_list=[email],
        fail_silently=False,
    )


def send_password_reset_code(user):
    now = timezone.now()

    with transaction.atomic():
        locked_user = (
            user.__class__.objects
            .select_for_update()
            .get(pk=user.pk)
        )

        reset = (
            PasswordReset.objects
            .select_for_update()
            .filter(user=locked_user)
            .first()
        )

        if reset:
            elapsed = (now - reset.sent_at).total_seconds()

            if elapsed < RESEND_COOLDOWN_SECONDS:
                raise ValueError(
                    "Please wait before requesting another code."
                )

        code = f"{secrets.randbelow(10 ** CODE_LENGTH):0{CODE_LENGTH}d}"

        if reset:
            reset.code_hash = make_password(code)
            reset.expires_at = now + timedelta(minutes=CODE_TTL_MINUTES)
            reset.attempts = 0
            reset.sent_at = now
            reset.verified_at = None
            reset.used_at = None
            reset.reset_token_hash = None
            reset.reset_token_expires_at = None
            reset.save(
                update_fields=[
                    "code_hash",
                    "expires_at",
                    "attempts",
                    "sent_at",
                    "verified_at",
                    "used_at",
                    "reset_token_hash",
                    "reset_token_expires_at",
                ]
            )
        else:
            reset = PasswordReset.objects.create(
                user=locked_user,
                code_hash=make_password(code),
                expires_at=now + timedelta(minutes=CODE_TTL_MINUTES),
                attempts=0,
                sent_at=now,
            )

        transaction.on_commit(
            lambda: send_password_reset_email(locked_user.email, code),
            robust=True,
        )

    return reset


def verify_password_reset_code(user, code):
    error = None
    reset_token = None

    with transaction.atomic():
        locked_user = (
            user.__class__.objects
            .select_for_update()
            .get(pk=user.pk)
        )

        reset = (
            PasswordReset.objects
            .select_for_update()
            .filter(user=locked_user)
            .first()
        )

        if reset is None or reset.used_at is not None:
            error = "Password reset request not found."

        elif reset.verified_at is not None:
            error = "Verification code has already been verified."

        elif reset.attempts >= MAX_ATTEMPTS:
            error = "Maximum verification attempts exceeded."

        else:
            now = timezone.now()

            if now >= reset.expires_at:
                error = "Verification code has expired."

            elif not check_password(code, reset.code_hash):
                reset.attempts += 1
                reset.save(update_fields=["attempts"])
                error = "Invalid verification code."

            else:
                reset_token = secrets.token_urlsafe(32)
                reset.verified_at = now
                reset.reset_token_hash = make_password(reset_token)
                reset.reset_token_expires_at = (
                    now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)
                )
                reset.save(
                    update_fields=[
                        "verified_at",
                        "reset_token_hash",
                        "reset_token_expires_at",
                    ]
                )

    if error:
        raise ValueError(error)

    return reset_token


def confirm_password_reset(user, reset_token, new_password):
    with transaction.atomic():
        locked_user = (
            user.__class__.objects
            .select_for_update()
            .get(pk=user.pk)
        )

        reset = (
            PasswordReset.objects
            .select_for_update()
            .filter(user=locked_user)
            .first()
        )

        if reset is None or reset.used_at is not None:
            raise ValueError("Password reset request not found.")

        now = timezone.now()

        if (
            reset.verified_at is None
            or reset.reset_token_hash is None
            or reset.reset_token_expires_at is None
        ):
            raise ValueError("Password reset token is missing.")

        if now >= reset.reset_token_expires_at:
            raise ValueError("Password reset token has expired.")

        if not check_password(reset_token, reset.reset_token_hash):
            raise ValueError("Invalid password reset token.")

        locked_user.set_password(new_password)
        locked_user.save(update_fields=["password"])

        reset.used_at = now
        reset.reset_token_hash = None
        reset.reset_token_expires_at = None
        reset.save(
            update_fields=[
                "used_at",
                "reset_token_hash",
                "reset_token_expires_at",
            ]
        )

    return True
