import logging

from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenRefreshView

from apps.accounts.serializers import (
    CustomTokenRefreshSerializer,
    LoginSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    PasswordResetVerifySerializer,
    RegistrationSerializer,
    ResendCodeSerializer,
    UserSerializer,
    VerifyEmailSerializer,
)
from apps.accounts.throttles import (
    EmailVerificationThrottle,
    LoginThrottle,
    PasswordResetConfirmThrottle,
    PasswordResetRequestThrottle,
    PasswordResetVerifyThrottle,
    RegistrationThrottle,
    ResendCodeThrottle,
)

logger = logging.getLogger(__name__)


class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [RegistrationThrottle]

    @extend_schema(
        request=RegistrationSerializer,
        responses={201: UserSerializer},
        tags=["Authentication"],
        summary="Register a new resident",
    )
    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            user = serializer.save()
        except Exception:
            logger.exception("Registration failed.")
            return Response(
                {"detail": "Registration failed. Please try again later."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        return Response(
            {
                "message": (
                    "Registration successful. "
                    "Check your email for the verification code."
                ),
                "user": UserSerializer(user).data,
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [EmailVerificationThrottle]

    @extend_schema(
        request=VerifyEmailSerializer,
        responses={
            200: inline_serializer(
                name="VerifyEmailResponse",
                fields={"message": serializers.CharField()},
            )
        },
        tags=["Authentication"],
        summary="Verify email address",
    )
    def post(self, request):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        return Response(
            {"message": "Email successfully verified."},
            status=status.HTTP_200_OK,
        )


class ResendCodeView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ResendCodeThrottle]

    @extend_schema(
        request=ResendCodeSerializer,
        responses={
            200: inline_serializer(
                name="ResendCodeResponse",
                fields={"message": serializers.CharField()},
            )
        },
        tags=["Authentication"],
        summary="Resend email verification code",
    )
    def post(self, request):
        serializer = ResendCodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {"message": "Verification code sent."},
            status=status.HTTP_200_OK,
        )


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    @extend_schema(
        request=LoginSerializer,
        tags=["Authentication"],
        summary="Authenticate user",
    )
    def post(self, request):
        serializer = LoginSerializer(
            data=request.data,
            context={"request": request},
        )

        if not serializer.is_valid():
            if serializer.errors.get("code") == ["email_not_verified"]:
                return Response(
                    serializer.errors,
                    status=status.HTTP_403_FORBIDDEN,
                )

            return Response(
                serializer.errors,
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            {
                "refresh": serializer.validated_data["refresh"],
                "access": serializer.validated_data["access"],
                "user": UserSerializer(
                    serializer.validated_data["user"]
                ).data,
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetRequestView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetRequestThrottle]

    @extend_schema(
        request=PasswordResetRequestSerializer,
        responses={
            200: inline_serializer(
                name="PasswordResetRequestResponse",
                fields={"message": serializers.CharField()},
            )
        },
        tags=["Authentication"],
        summary="Request password reset code",
    )
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {
                "message": (
                    "If an eligible account exists, "
                    "a recovery code will be sent."
                )
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetVerifyView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetVerifyThrottle]

    @extend_schema(
        request=PasswordResetVerifySerializer,
        responses={
            200: inline_serializer(
                name="PasswordResetVerifyResponse",
                fields={
                    "message": serializers.CharField(),
                    "reset_token": serializers.CharField(),
                },
            )
        },
        tags=["Authentication"],
        summary="Verify password reset code",
    )
    def post(self, request):
        serializer = PasswordResetVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        return Response(
            {
                "message": "Recovery code verified.",
                "reset_token": serializer.validated_data["reset_token"],
            },
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetConfirmThrottle]

    @extend_schema(
        request=PasswordResetConfirmSerializer,
        responses={
            200: inline_serializer(
                name="PasswordResetConfirmResponse",
                fields={"message": serializers.CharField()},
            )
        },
        tags=["Authentication"],
        summary="Confirm password reset",
    )
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        return Response(
            {"message": "Password successfully changed."},
            status=status.HTTP_200_OK,
        )


class CustomTokenRefreshView(TokenRefreshView):
    permission_classes = [AllowAny]
    serializer_class = CustomTokenRefreshSerializer
