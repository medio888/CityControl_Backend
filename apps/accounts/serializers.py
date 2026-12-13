from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import UserRole
from apps.accounts.services.email_verification import (
    send_verification_code,
    verify_email_code,
)
from apps.accounts.services.password_reset import (
    confirm_password_reset,
    send_password_reset_code,
    verify_password_reset_code,
)

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "phone_number",
            "full_name",
            "role",
            "is_email_verified",
        ]
        read_only_fields = fields


class RegistrationSerializer(serializers.ModelSerializer):
    password = serializers.CharField(
        write_only=True,
        min_length=8,
        style={"input_type": "password"},
    )

    class Meta:
        model = User
        fields = [
            "email",
            "phone_number",
            "full_name",
            "password",
        ]

    def validate_email(self, value):
        value = value.strip().lower()
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError(
                "A user with this email already exists."
            )
        return value

    def validate_phone_number(self, value):
        if value:
            value = value.strip()
            if User.objects.filter(phone_number=value).exists():
                raise serializers.ValidationError(
                    "A user with this phone number already exists."
                )
        return value or None

    def create(self, validated_data):
        user = User.objects.create_user(
            email=validated_data["email"],
            password=validated_data["password"],
            phone_number=validated_data.get("phone_number"),
            full_name=validated_data.get("full_name", ""),
            role=UserRole.RESIDENT,
        )

        send_verification_code(user)
        return user


class VerifyEmailSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(min_length=6, max_length=6)

    def validate(self, attrs):
        email = attrs["email"].strip().lower()

        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            raise serializers.ValidationError(
                {"email": "User with this email was not found."}
            )

        try:
            verify_email_code(user, attrs["code"])
        except ValueError as exc:
            raise serializers.ValidationError({"code": str(exc)})

        attrs["user"] = user
        return attrs


class ResendCodeSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        try:
            self.user = User.objects.get(email__iexact=value.strip())
        except User.DoesNotExist:
            raise serializers.ValidationError(
                "User with this email was not found."
            )

        if self.user.is_email_verified:
            raise serializers.ValidationError(
                "Email address is already verified."
            )

        return value

    def create(self, validated_data):
        try:
            send_verification_code(self.user)
        except ValueError as exc:
            raise serializers.ValidationError(str(exc))

        return self.user


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField()
    password = serializers.CharField(
        write_only=True,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        identifier = attrs["identifier"].strip()
        password = attrs["password"]

        user = authenticate(
            request=self.context.get("request"),
            identifier=identifier,
            password=password,
        )

        if user is None:
            raise serializers.ValidationError(
                {"detail": "Invalid email/phone number or password."}
            )

        if not user.is_email_verified and user.role == UserRole.RESIDENT:
            raise serializers.ValidationError(
                {
                    "detail": "Email address must be verified before login.",
                    "code": "email_not_verified",
                }
            )

        refresh = RefreshToken.for_user(user)

        attrs["user"] = user
        attrs["refresh"] = str(refresh)
        attrs["access"] = str(refresh.access_token)

        return attrs


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def create(self, validated_data):
        email = validated_data["email"].strip().lower()

        user = User.objects.filter(
            email__iexact=email,
            is_email_verified=True,
            is_active=True,
        ).first()

        if user:
            try:
                send_password_reset_code(user)
            except ValueError:
                pass

        return {}


class PasswordResetVerifySerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(min_length=6, max_length=6)

    def validate(self, attrs):
        email = attrs["email"].strip().lower()

        user = User.objects.filter(
            email__iexact=email,
            is_email_verified=True,
            is_active=True,
        ).first()

        if user is None:
            raise serializers.ValidationError(
                {"detail": "Invalid or expired verification code."}
            )

        try:
            reset_token = verify_password_reset_code(user, attrs["code"])
        except ValueError:
            raise serializers.ValidationError(
                {"detail": "Invalid or expired verification code."}
            )

        attrs["user"] = user
        attrs["reset_token"] = reset_token
        return attrs


class PasswordResetConfirmSerializer(serializers.Serializer):
    email = serializers.EmailField()
    reset_token = serializers.CharField(
        write_only=True,
        min_length=20,
        max_length=128,
        trim_whitespace=False,
    )
    new_password = serializers.CharField(
        write_only=True,
        min_length=8,
        style={"input_type": "password"},
    )

    def validate(self, attrs):
        email = attrs["email"].strip().lower()

        user = User.objects.filter(
            email__iexact=email,
            is_email_verified=True,
            is_active=True,
        ).first()

        if user is None:
            raise serializers.ValidationError(
                {"detail": "Invalid password reset request."}
            )

        try:
            validate_password(attrs["new_password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {"new_password": list(exc.messages)}
            )

        attrs["user"] = user
        return attrs

    def save(self, **kwargs):
        try:
            confirm_password_reset(
                self.validated_data["user"],
                self.validated_data["reset_token"],
                self.validated_data["new_password"],
            )
        except ValueError:
            raise serializers.ValidationError(
                {"detail": "Invalid or expired password reset request."}
            )

        return self.validated_data["user"]


class CustomTokenRefreshSerializer(TokenRefreshSerializer):
    pass
