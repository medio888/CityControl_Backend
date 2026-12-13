from rest_framework.throttling import AnonRateThrottle


class RegistrationThrottle(AnonRateThrottle):
    scope = "registration"


class EmailVerificationThrottle(AnonRateThrottle):
    scope = "email_verification"


class ResendCodeThrottle(AnonRateThrottle):
    scope = "resend_code"


class PasswordResetRequestThrottle(AnonRateThrottle):
    scope = "password_reset_request"


class PasswordResetVerifyThrottle(AnonRateThrottle):
    scope = "password_reset_verify"


class PasswordResetConfirmThrottle(AnonRateThrottle):
    scope = "password_reset_confirm"


class LoginThrottle(AnonRateThrottle):
    scope = "login"
