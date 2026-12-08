from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q


class EmailOrPhoneBackend(ModelBackend):
    def authenticate(
        self,
        request,
        username=None,
        password=None,
        identifier=None,
        **kwargs,
    ):
        identifier = identifier or username or kwargs.get("email")

        if not identifier or not password:
            return None

        User = get_user_model()

        normalized = identifier.strip().lower()

        user = User.objects.filter(
            Q(email__iexact=normalized)
            | Q(phone_number=identifier.strip())
        ).first()

        if user is None:
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user

        return None
