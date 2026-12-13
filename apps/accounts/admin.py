from django.contrib import admin

from apps.accounts.models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = (
        "email",
        "full_name",
        "role",
        "is_email_verified",
        "is_active",
        "is_staff",
        "date_joined",
    )

    list_filter = (
        "role",
        "is_email_verified",
        "is_active",
        "is_staff",
    )

    search_fields = (
        "email",
        "full_name",
        "phone_number",
    )

    ordering = ("-date_joined",)

    readonly_fields = (
        "password",
        "date_joined",
        "updated_at",
        "last_login",
    )

    fieldsets = (
        (
            "Account",
            {
                "fields": (
                    "email",
                    "phone_number",
                    "full_name",
                    "password",
                )
            },
        ),
        (
            "Role and permissions",
            {
                "fields": (
                    "role",
                    "is_email_verified",
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Dates",
            {
                "fields": (
                    "last_login",
                    "date_joined",
                    "updated_at",
                )
            },
        ),
    )
